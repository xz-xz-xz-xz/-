from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit, join_room, leave_room
import json
import emoji
import re

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret!'
socketio = SocketIO(app, cors_allowed_origins="*")

# 在线用户列表
online_users = {}
# 配置文件路径
CONFIG_FILE = 'config.json'

# 加载配置
def load_config():
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        # 默认配置
        default_config = {
            "server_addresses": [
                {"name": "默认服务器", "url": "http://localhost:5000"}
            ]
        }
        # 创建默认配置文件
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(default_config, f, ensure_ascii=False, indent=4)
        return default_config

# 川小农AI交互功能
def chuanxiaonong_response(user_message):
    response = ""
    # 检测是否包含'俺不得劲'
    if '俺不得劲' in user_message:
        response += "不哭不哭喝奶耐~ "
    
    # 检测是否提到其他学校
    other_schools = ['北京大学', '清华大学', '复旦大学', '上海交通大学', '浙江大学', 
                    '武汉大学', '南京大学', '华中科技大学', '中山大学', '同济大学']
    mentioned_schools = [school for school in other_schools if school in user_message]
    if mentioned_schools:
        response += f"我注意到你提到了{mentioned_schools[0]}。四川农业大学也是一所很棒的学校呢，这里有优美的校园环境和优秀的师资力量，相信你在这里也能度过美好的时光！"
    else:
        # 心理辅导回复
        if '压力' in user_message or '焦虑' in user_message:
            response += "我理解你的感受。压力和焦虑是很常见的情绪，试着深呼吸，找到适合自己的放松方式，比如运动、听音乐或者和朋友倾诉。记住，你并不孤单，有什么心事都可以和我说哦！"
        elif '难过' in user_message or '伤心' in user_message:
            response += "别难过啦，生活中总有起伏。给自己一点时间调整，一切都会好起来的。如果你愿意的话，我可以做你的倾听者。"
        elif '开心' in user_message or '快乐' in user_message:
            response += "太棒了！看到你开心我也很开心！保持这份好心情，继续享受美好的一天吧！"
        elif '四川农业大学' in user_message or '川农' in user_message:
            response += "四川农业大学是我们共同的家！这里有浓厚的学术氛围和温暖的校园文化，希望你在这里收获满满！"
        else:
            response += "你好呀！我是四川农业大学的心理辅导员川小农，有什么可以帮你的吗？无论是学习压力、人际关系还是其他困扰，都可以和我聊聊哦！"
    
    return response

# 解析@命令
def parse_command(message, username):
    # 检查@电影命令
    movie_match = re.search(r'@电影\s+(https?://[^\s]+)', message)
    if movie_match:
        url = movie_match.group(1)
        # 生成iframe嵌入代码
        iframe_code = f'<iframe width="400" height="400" src="{url}" frameborder="0" allowfullscreen></iframe>'
        return {
            'type': 'movie',
            'content': iframe_code,
            'original_message': message
        }
    
    # 检查@川小农命令
    if message.strip().startswith('@川小农'):
        # 提取用户实际问题（去掉@川小农前缀）
        user_question = message[4:].strip()
        ai_response = chuanxiaonong_response(user_question)
        return {
            'type': 'ai',
            'content': ai_response,
            'original_message': message
        }
    
    # 普通消息，转换emoji
    content = emoji.emojize(message, language='alias')
    return {
        'type': 'text',
        'content': content,
        'original_message': message
    }

@app.route('/')
def index():
    return render_template('login.html')

@app.route('/chat')
def chat():
    username = request.args.get('username')
    server = request.args.get('server')
    if not username:
        return render_template('login.html')
    return render_template('chat.html', username=username, server=server)

@app.route('/config')
def get_config():
    config = load_config()
    return jsonify(config)

@socketio.on('connect')
def handle_connect():
    print('Client connected')

@socketio.on('disconnect')
def handle_disconnect():
    sid = request.sid
    # 移除断开连接的用户
    if sid in online_users:
        username = online_users[sid]
        del online_users[sid]
        # 通知所有人用户离开
        emit('user_left', {'username': username}, broadcast=True)
        # 发送更新后的在线用户列表
        emit('update_users', {'users': list(online_users.values())}, broadcast=True)

@socketio.on('join')
def handle_join(data):
    username = data['username']
    sid = request.sid
    
    # 检查用户名是否已存在
    if username in online_users.values():
        emit('join_error', {'message': '用户名已存在，请选择其他昵称'})
        return
    
    # 添加用户到在线列表
    online_users[sid] = username
    join_room('chat_room')
    
    # 通知新用户加入成功
    emit('join_success', {'username': username})
    
    # 通知所有人有新用户加入
    emit('user_joined', {'username': username}, broadcast=True, include_self=False)
    
    # 发送更新后的在线用户列表
    emit('update_users', {'users': list(online_users.values())}, broadcast=True)

@socketio.on('send_message')
def handle_message(data):
    username = data['username']
    message = data['message']
    
    # 解析消息，处理@命令
    parsed_result = parse_command(message, username)
    
    # 构建响应数据
    response_data = {
        'username': username,
        'type': parsed_result['type'],
        'content': parsed_result['content'],
        'original_message': parsed_result.get('original_message', '')
    }
    
    # 发送消息到房间
    if parsed_result['type'] == 'ai':
        # AI响应需要特殊处理，显示为川小农的回复
        emit('receive_message', {
            'username': '川小农',
            'type': 'text',
            'content': parsed_result['content'],
            'original_message': parsed_result.get('original_message', '')
        }, room='chat_room')
    else:
        # 确保普通消息格式正确
        emit('receive_message', {
            'username': username,
            'type': parsed_result['type'],
            'content': parsed_result['content'],
            'original_message': parsed_result.get('original_message', '')
        }, room='chat_room')

if __name__ == '__main__':
    # 加载配置
    load_config()
    # 使用eventlet作为WebSocket服务器
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
