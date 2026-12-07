from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker
from fastapi.staticfiles import StaticFiles
import uuid
import uvicorn
import shutil
import os

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

os.makedirs("avatars", exist_ok=True)

# ================= БАЗА ДАННЫХ =================
DATABASE_URL = "sqlite:///./messenger.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class UserDB(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    password = Column(String)
    avatar = Column(String, default="")
    is_premium = Column(Boolean, default=False)

class MessageDB(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String)
    text = Column(String)
    type = Column(String, default="text")

Base.metadata.create_all(bind=engine)

class Reg(BaseModel):
    username: str
    password: str

tokens = {}

# ================= API РОУТЫ =================
@app.post("/register")
def register(u: Reg):
    db = SessionLocal()
    if db.query(UserDB).filter(UserDB.username == u.username).first():
        db.close()
        return {"error": "Логин занят"}
    db.add(UserDB(username=u.username, password=u.password))
    db.commit()
    db.close()
    return {"ok": True}

@app.post("/login")
def login(u: Reg):
    db = SessionLocal()
    user = db.query(UserDB).filter(UserDB.username == u.username).first()
    db.close()
    if not user or user.password != u.password:
        return {"error": "Неверный логин или пароль"}
    token = str(uuid.uuid4())
    tokens[token] = u.username
    return {"token": token, "premium": user.is_premium, "username": u.username, "avatar": user.avatar}

@app.post("/upload_avatar")
def upload_avatar(token: str = Form(...), file: UploadFile = File(...)):
    user_name = tokens.get(token)
    if not user_name:
        return {"error": "Нет доступа"}
    file_path = f"avatars/{user_name}.jpg"
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    db = SessionLocal()
    user = db.query(UserDB).filter(UserDB.username == user_name).first()
    user.avatar = f"/avatars/{user_name}.jpg"
    db.commit()
    db.close()
    return {"ok": True, "avatar": user.avatar}

app.mount("/avatars", StaticFiles(directory="avatars"), name="avatars")

@app.get("/messages")
def get_messages():
    db = SessionLocal()
    msgs = db.query(MessageDB).order_by(MessageDB.id.desc()).limit(50).all()
    db.close()
    result = [{"user": m.username, "text": m.text, "type": m.type} for m in msgs]
    return {"messages": result[::-1]}

# ================= WEBSOCKET =================
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except:
                pass

manager = ConnectionManager()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str):
    user_name = tokens.get(token)
    if not user_name:
        await websocket.close()
        return
    await manager.connect(websocket)
    
    try:
        while True:
            data = await websocket.receive_json()
            db = SessionLocal()
            new_msg = MessageDB(username=user_name, text=data["text"], type=data.get("type", "text"))
            db.add(new_msg)
            db.commit()
            db.close()
            await manager.broadcast({"user": user_name, "text": data["text"], "type": data.get("type", "text")})
    except WebSocketDisconnect:
        manager.disconnect(websocket)

# ================= HTML ВЕБ-ИНТЕРФЕЙС =================
@app.get("/", response_class=HTMLResponse)
def read_index():
    return """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Мой Мессенджер</title>
    <style>
        body { font-family: Arial, sans-serif; background-color: #17212b; color: white; margin: 0; padding: 0; display: flex; flex-direction: column; height: 100vh; }
        #login-screen { padding: 20px; display: flex; flex-direction: column; justify-content: center; height: 100%; }
        input { padding: 10px; margin: 10px 0; border-radius: 5px; border: none; background: #242f3d; color: white; }
        button { padding: 10px; background: #2481cc; color: white; border: none; border-radius: 5px; cursor: pointer; font-size: 16px; }
        #chat-screen { display: none; flex-direction: column; height: 100%; }
        #header { background: #242f3d; padding: 15px; text-align: center; font-weight: bold; }
        #messages { flex: 1; overflow-y: auto; padding: 10px; display: flex; flex-direction: column; }
        .message { margin: 5px 0; padding: 10px; border-radius: 10px; background: #242f3d; max-width: 80%; word-wrap: break-word; }
        .my-msg { align-self: flex-end; background: #2481cc; }
        .system-msg { align-self: center; background: transparent; color: gray; font-size: 12px; }
        #input-area { display: flex; padding: 10px; background: #242f3d; }
        #msg-input { flex: 1; margin: 0; margin-right: 10px; }
        .avatar { width: 30px; height: 30px; border-radius: 50%; margin-right: 10px; object-fit: cover; background: gray; }
        .msg-row { display: flex; align-items: flex-start; margin-bottom: 10px; }
    </style>
</head>
<body>
<div id="login-screen">
    <h2 style="text-align:center;">Вход в Мессенджер</h2>
    <input type="text" id="username" placeholder="Логин">
    <input type="password" id="password" placeholder="Пароль">
    <button onclick="login()">Войти</button>
    <button onclick="register()" style="background: #333; margin-top: 10px;">Регистрация</button>
    <p id="status" style="color: red; text-align: center;"></p>
</div>
<div id="chat-screen">
    <div id="header">Общий чат <button onclick="call()" style="padding:5px; font-size:12px; margin-left:10px;">📞 Позвонить</button></div>
    <div id="messages"></div>
    <div id="input-area">
        <input type="text" id="msg-input" placeholder="Сообщение...">
        <button onclick="send()">Отправить</button>
    </div>
</div>
<script>
    let token = "";
    let username = "";
    let ws;
    const serverIp = window.location.host;
    async function login() {
        const user = document.getElementById('username').value;
        const pass = document.getElementById('password').value;
        const res = await fetch('/login', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({username: user, password: pass}) });
        const data = await res.json();
        if (data.token) {
            token = data.token; username = data.username;
            document.getElementById('login-screen').style.display = 'none';
            document.getElementById('chat-screen').style.display = 'flex';
            connectWS();
        } else { document.getElementById('status').innerText = data.error; }
    }
    async function register() {
        const user = document.getElementById('username').value;
        const pass = document.getElementById('password').value;
        const res = await fetch('/register', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({username: user, password: pass}) });
        const data = await res.json();
        document.getElementById('status').innerText = data.ok ? "Успешно! Войдите." : data.error;
    }
    function connectWS() {
        ws = new WebSocket(`ws://${serverIp}/ws?token=${token}`);
        ws.onmessage = (event) => {
            const msg = JSON.parse(event.data);
            const msgDiv = document.createElement('div');
            msgDiv.className = 'msg-row';
            if (msg.user === username) msgDiv.classList.add('my-msg');
            if (msg.type === 'call') {
                msgDiv.innerHTML = `<span>📞 <b>${msg.user}</b> звонит...</span>`;
                msgDiv.style.color = 'green';
            } else {
                msgDiv.innerHTML = `<img src="/avatars/${msg.user}.jpg" class="avatar" onerror="this.src='data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'"> <span><b>${msg.user}:</b> ${msg.text}</span>`;
            }
            document.getElementById('messages').appendChild(msgDiv);
            document.getElementById('messages').scrollTop = document.getElementById('messages').scrollHeight;
        };
    }
    function send() { const text = document.getElementById('msg-input').value; if (text.trim() && ws) { ws.send(JSON.stringify({text: text, type: "text"})); document.getElementById('msg-input').value = ''; } }
    function call() { if (ws) ws.send(JSON.stringify({text: "Входящий звонок...", type: "call"})); }
    document.getElementById('msg-input').addEventListener('keypress', function (e) { if (e.key === 'Enter') send(); });
</script>
</body>
</html>
    """

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=12370)
