# Smart Focus Tracker - Flask Backend
# Requirements: pip install flask flask-cors sqlite3 datetime

from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
import json
from datetime import datetime, date
import os

app = Flask(__name__)
CORS(app)  # Enable CORS for frontend communication

# Database configuration
DATABASE = 'focus_tracker.db'

def get_db_connection():
    """Create database connection"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_database():
    """Initialize database with required tables"""
    conn = get_db_connection()
    
    # Users table (for future multi-user support)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Sessions table
    conn.execute('''
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER DEFAULT 1,
            session_type TEXT NOT NULL,
            duration INTEGER NOT NULL,
            completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            date TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Distractions table
    conn.execute('''
        CREATE TABLE IF NOT EXISTS distractions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER DEFAULT 1,
            text TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            date TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Daily stats table
    conn.execute('''
        CREATE TABLE IF NOT EXISTS daily_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER DEFAULT 1,
            date TEXT NOT NULL,
            total_focus_time INTEGER DEFAULT 0,
            completed_sessions INTEGER DEFAULT 0,
            distraction_count INTEGER DEFAULT 0,
            UNIQUE(user_id, date),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Insert default user if not exists
    conn.execute('''
        INSERT OR IGNORE INTO users (id, username, email) 
        VALUES (1, 'default_user', 'user@example.com')
    ''')
    
    conn.commit()
    conn.close()

# API Routes

@app.route('/')
def home():
    """API home endpoint"""
    return jsonify({
        "message": "Smart Focus Tracker API",
        "version": "1.0.0",
        "endpoints": {
            "sessions": "/api/sessions",
            "distractions": "/api/distractions", 
            "stats": "/api/stats",
            "daily_stats": "/api/daily-stats"
        }
    })

@app.route('/api/sessions', methods=['GET', 'POST'])
def handle_sessions():
    """Handle session operations"""
    if request.method == 'GET':
        # Get sessions for today or specific date
        target_date = request.args.get('date', str(date.today()))
        user_id = request.args.get('user_id', 1)
        
        conn = get_db_connection()
        sessions = conn.execute('''
            SELECT * FROM sessions 
            WHERE user_id = ? AND date = ?
            ORDER BY completed_at DESC
        ''', (user_id, target_date)).fetchall()
        conn.close()
        
        return jsonify([dict(session) for session in sessions])
    
    elif request.method == 'POST':
        # Create new session
        data = request.get_json()
        
        required_fields = ['session_type', 'duration']
        if not all(field in data for field in required_fields):
            return jsonify({'error': 'Missing required fields'}), 400
        
        user_id = data.get('user_id', 1)
        session_type = data['session_type']
        duration = data['duration']
        session_date = data.get('date', str(date.today()))
        
        conn = get_db_connection()
        
        # Insert session
        cursor = conn.execute('''
            INSERT INTO sessions (user_id, session_type, duration, date)
            VALUES (?, ?, ?, ?)
        ''', (user_id, session_type, duration, session_date))
        
        session_id = cursor.lastrowid
        
        # Update daily stats
        update_daily_stats(conn, user_id, session_date, session_type, duration)
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'id': session_id,
            'message': 'Session created successfully'
        }), 201

@app.route('/api/distractions', methods=['GET', 'POST'])
def handle_distractions():
    """Handle distraction operations"""
    if request.method == 'GET':
        # Get distractions for today or specific date
        target_date = request.args.get('date', str(date.today()))
        user_id = request.args.get('user_id', 1)
        
        conn = get_db_connection()
        distractions = conn.execute('''
            SELECT * FROM distractions 
            WHERE user_id = ? AND date = ?
            ORDER BY created_at DESC
        ''', (user_id, target_date)).fetchall()
        conn.close()
        
        return jsonify([dict(distraction) for distraction in distractions])
    
    elif request.method == 'POST':
        # Create new distraction note
        data = request.get_json()
        
        if 'text' not in data:
            return jsonify({'error': 'Missing text field'}), 400
        
        user_id = data.get('user_id', 1)
        text = data['text']
        distraction_date = data.get('date', str(date.today()))
        
        conn = get_db_connection()
        
        # Insert distraction
        cursor = conn.execute('''
            INSERT INTO distractions (user_id, text, date)
            VALUES (?, ?, ?)
        ''', (user_id, text, distraction_date))
        
        distraction_id = cursor.lastrowid
        
        # Update daily stats
        update_daily_stats(conn, user_id, distraction_date, distraction_count=1)
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'id': distraction_id,
            'message': 'Distraction note saved successfully'
        }), 201

@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get user statistics"""
    user_id = request.args.get('user_id', 1)
    target_date = request.args.get('date', str(date.today()))
    
    conn = get_db_connection()
    
    # Get daily stats
    daily_stats = conn.execute('''
        SELECT * FROM daily_stats 
        WHERE user_id = ? AND date = ?
    ''', (user_id, target_date)).fetchone()
    
    # Get session breakdown
    session_breakdown = conn.execute('''
        SELECT session_type, COUNT(*) as count, SUM(duration) as total_duration
        FROM sessions 
        WHERE user_id = ? AND date = ?
        GROUP BY session_type
    ''', (user_id, target_date)).fetchall()
    
    conn.close()
    
    stats = {
        'date': target_date,
        'total_focus_time': daily_stats['total_focus_time'] if daily_stats else 0,
        'completed_sessions': daily_stats['completed_sessions'] if daily_stats else 0,
        'distraction_count': daily_stats['distraction_count'] if daily_stats else 0,
        'session_breakdown': [dict(session) for session in session_breakdown]
    }
    
    return jsonify(stats)

@app.route('/api/daily-stats', methods=['GET'])
def get_daily_stats():
    """Get daily stats for a date range"""
    user_id = request.args.get('user_id', 1)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    conn = get_db_connection()
    
    query = '''
        SELECT * FROM daily_stats 
        WHERE user_id = ?
    '''
    params = [user_id]
    
    if start_date:
        query += ' AND date >= ?'
        params.append(start_date)
    
    if end_date:
        query += ' AND date <= ?'
        params.append(end_date)
    
    query += ' ORDER BY date DESC'
    
    daily_stats = conn.execute(query, params).fetchall()
    conn.close()
    
    return jsonify([dict(stat) for stat in daily_stats])

@app.route('/api/export', methods=['GET'])
def export_data():
    """Export user data for external analysis"""
    user_id = request.args.get('user_id', 1)
    format_type = request.args.get('format', 'json')  # json, csv
    
    conn = get_db_connection()
    
    # Get all user data
    sessions = conn.execute('''
        SELECT * FROM sessions WHERE user_id = ? ORDER BY completed_at DESC
    ''', (user_id,)).fetchall()
    
    distractions = conn.execute('''
        SELECT * FROM distractions WHERE user_id = ? ORDER BY created_at DESC
    ''', (user_id,)).fetchall()
    
    daily_stats = conn.execute('''
        SELECT * FROM daily_stats WHERE user_id = ? ORDER BY date DESC
    ''', (user_id,)).fetchall()
    
    conn.close()
    
    export_data = {
        'export_date': str(datetime.now()),
        'user_id': user_id,
        'sessions': [dict(session) for session in sessions],
        'distractions': [dict(distraction) for distraction in distractions],
        'daily_stats': [dict(stat) for stat in daily_stats]
    }
    
    if format_type == 'csv':
        # For CSV export, you could use pandas or csv module
        # This is a simplified JSON response for now
        return jsonify({
            'message': 'CSV export not implemented yet',
            'data': export_data
        })
    
    return jsonify(export_data)

@app.route('/api/settings', methods=['GET', 'POST'])
def handle_settings():
    """Handle user settings"""
    if request.method == 'GET':
        # Return default settings for now
        return jsonify({
            'focus_duration': 25,
            'break_duration': 5,
            'long_break_duration': 15,
            'sessions_until_long_break': 4,
            'sound_enabled': True,
            'notifications_enabled': True
        })
    
    elif request.method == 'POST':
        # In a real app, you'd save these to a settings table
        data = request.get_json()
        return jsonify({
            'message': 'Settings saved successfully',
            'settings': data
        })

def update_daily_stats(conn, user_id, date, session_type=None, duration=0, distraction_count=0):
    """Update daily statistics"""
    
    # Get existing stats
    existing = conn.execute('''
        SELECT * FROM daily_stats WHERE user_id = ? AND date = ?
    ''', (user_id, date)).fetchone()
    
    if existing:
        # Update existing record
        new_focus_time = existing['total_focus_time']
        new_sessions = existing['completed_sessions']
        new_distractions = existing['distraction_count'] + distraction_count
        
        if session_type == 'focus':
            new_focus_time += duration
            new_sessions += 1
        elif session_type == 'break':
            new_sessions += 1
        
        conn.execute('''
            UPDATE daily_stats 
            SET total_focus_time = ?, completed_sessions = ?, distraction_count = ?
            WHERE user_id = ? AND date = ?
        ''', (new_focus_time, new_sessions, new_distractions, user_id, date))
    
    else:
        # Create new record
        focus_time = duration if session_type == 'focus' else 0
        sessions = 1 if session_type in ['focus', 'break'] else 0
        
        conn.execute('''
            INSERT INTO daily_stats (user_id, date, total_focus_time, completed_sessions, distraction_count)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, date, focus_time, sessions, distraction_count))

if __name__ == '__main__':
    # Initialize database
    init_database()
    
    # Run the Flask app
    app.run(debug=True, host='0.0.0.0', port=5000)