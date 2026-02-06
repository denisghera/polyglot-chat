import eventlet
eventlet.monkey_patch()  # Required for best performance with SocketIO

import os
from dotenv import load_dotenv

from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, join_room, leave_room, emit
import requests
import random
import string

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'default-key-for-dev')
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

users = {}

rooms = {
    'General': {'count': 0},
    'Tech': {'count': 0},
    'Gaming': {'count': 0},
    'Movies': {'count': 0}
}

def generate_room_code(length=6):
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/rooms')
def get_rooms():
    """API to fetch active rooms for the lobby"""
    return jsonify(rooms)


@socketio.on('join')
def on_join(data):
    username = data['username']
    room = data['room']
    lang = data['lang']
    is_reconnect = data.get('reconnect', False)

    # If it's a fresh join (not a reconnect), ensure name is unique
    if not is_reconnect:
        for user in users.values():
            if user['username'] == username and user['room'] == room:
                emit('error', {'msg': f'Username "{username}" is already taken in this room.'})
                return

    if room not in rooms:
        rooms[room] = {'count': 0}
    
    join_room(room)
    users[request.sid] = {'username': username, 'room': room, 'lang': lang}
    rooms[room]['count'] += 1
    
    emit('join_success', {'username': username, 'room': room, 'lang': lang})
    
    emit('status', {'msg': f'{username} joined the room.'}, to=room)
    
    socketio.emit('update_room_list', rooms)

@socketio.on('message')
def handle_message(data):
    msg = data['msg']
    sender_sid = request.sid
    
    if sender_sid not in users:
        return

    sender_user = users[sender_sid]
    room = sender_user['room']
    original_lang = sender_user['lang']
    sender_name = sender_user['username']

    # Get all users in this specific room
    room_users = [
        (sid, u['lang']) 
        for sid, u in users.items() 
        if u['room'] == room
    ]

    for target_sid, target_lang in room_users:
        if target_lang == original_lang:
            final_msg = msg
        else:
            try:
                # Google Translate (Unofficial)
                url = "https://translate.googleapis.com/translate_a/single"
                params = {
                    "client": "gtx", "sl": original_lang, "tl": target_lang, "dt": "t", "q": msg
                }
                res = requests.get(url, params=params).json()
                final_msg = "".join([s[0] for s in res[0] if s[0]])
            except:
                final_msg = msg # Fallback if API fails

        emit('message', {
            'msg': final_msg, 
            'user': sender_name,
            'is_me': (target_sid == sender_sid) # Helper for UI styling
        }, to=target_sid)

@socketio.on('disconnect')
def on_disconnect():
    if request.sid in users:
        user = users[request.sid]
        room = user['room']
        name = user['username']
        
        if room in rooms:
            rooms[room]['count'] -= 1
            if rooms[room]['count'] <= 0 and room not in ['General', 'Tech', 'Gaming', 'Movies']:
                del rooms[room] # Delete temporary rooms if empty

        del users[request.sid]
        
        emit('status', {'msg': f'{name} left.'}, to=room)
        socketio.emit('update_room_list', rooms)

if __name__ == '__main__':
    socketio.run(app, debug=True)