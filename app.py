from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from main import run_agent

app = FastAPI(title="Агент магазина курсов")

PAGE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Агент магазина курсов</title>
<style>
body{font:16px system-ui;max-width:760px;margin:32px auto;padding:0 16px;background:#f6f7fb;color:#172033}
h1{font-size:26px}.chat{height:65vh;overflow:auto;background:white;border:1px solid #d9deea;border-radius:12px;padding:16px}
.msg{white-space:pre-wrap;margin:10px 0;padding:12px 14px;border-radius:10px;max-width:85%}.user{background:#e8efff;margin-left:auto}.agent{background:#f0f1f5}
form{display:flex;gap:8px;margin-top:12px}input{flex:1;padding:12px;border:1px solid #aeb8ca;border-radius:8px;font-size:16px}button{padding:12px 18px;border:0;border-radius:8px;background:#2457d6;color:white;font-size:16px;cursor:pointer}
</style>
</head>
<body>
<h1>Агент магазина курсов</h1>
<p>Спроси про курс или заказ. Для заказа укажи email.</p>
<div id="chat" class="chat"></div>
<form id="form"><input id="question" autocomplete="off" placeholder="Например: Сколько стоит SQL с нуля?" required><button>Отправить</button></form>
<script>
const chat=document.getElementById('chat');
function add(role,text){const d=document.createElement('div');d.className='msg '+role;d.textContent=text;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;return d}
document.getElementById('form').addEventListener('submit',async e=>{e.preventDefault();const input=document.getElementById('question');const question=input.value.trim();if(!question)return;add('user','Вы: '+question);input.value='';const pending=add('agent','Агент печатает…');try{const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question})});const data=await r.json();pending.textContent='Агент: '+data.answer}catch(err){pending.textContent='Ошибка связи с сервером.'}});
</script>
</body>
</html>"""

class ChatRequest(BaseModel):
    question: str

@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE

@app.post("/chat")
def chat(request: ChatRequest):
    return {"answer": run_agent(request.question, allow_refund=False)}
