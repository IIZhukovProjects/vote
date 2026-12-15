import hashlib
import hmac
import re
import secrets
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from generated.api.polls import Polls
from generated.app import create_app as generated_app
from generated.config import VoteConfig
from persistence import Repository
from settings import Settings

COOKIE='vote_browser'
HEADERS={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}

def identity(runtime, request):
    value=request.cookies.get(COOKIE,'')
    token,_,signature=value.partition('.')
    key=runtime.settings.vote_signing_secret.get_secret_value().encode()
    valid=bool(re.fullmatch(r'[a-f0-9]{64}',token)) and hmac.compare_digest(signature,hmac.new(key,token.encode(),hashlib.sha256).hexdigest())
    return hashlib.sha256(token.encode()).hexdigest() if valid else None

def write_identity(context):
    request=context.request
    origin=request.headers.get('origin')
    if origin and origin!=context.runtime.settings.vote_origin:
        raise HTTPException(403,'Недопустимый источник запроса.')
    if request.headers.get('sec-fetch-site')=='cross-site':
        raise HTTPException(403,'Недопустимый источник запроса.')
    voter=identity(context.runtime,request)
    if voter is None:raise HTTPException(401,'Обновите страницу перед голосованием.')
    return voter

def response(runtime,data,status=200):
    return JSONResponse({**data,'results_refresh_ms':runtime.config.get(VoteConfig).results_refresh_ms},status_code=status,headers=HEADERS)

class API(Polls):
    async def get_session(self, *, context):
        runtime,request=context.runtime,context.request
        result=response(runtime,{'ready':True})
        if identity(runtime,request) is None:
            token=secrets.token_hex(32)
            key=runtime.settings.vote_signing_secret.get_secret_value().encode()
            value=token+'.'+hmac.new(key,token.encode(),hashlib.sha256).hexdigest()
            result.set_cookie(COOKIE,value,httponly=True,secure=runtime.settings.vote_origin.startswith('https:'),samesite='lax',path='/api/',max_age=31536000)
        return result

    async def create_poll(self, *, context, body):
        voter=write_identity(context)
        question=body.question.strip()
        answers=[a.strip() for a in body.options]
        if not question or any(not a for a in answers) or len({a.casefold() for a in answers})!=len(answers):
            raise HTTPException(422,'Введите вопрос и от 2 до 8 разных непустых вариантов.')
        identifier=await context.runtime.repository.create(question,answers,voter,context.request.client.host if context.request.client else 'unknown')
        return response(context.runtime,{'id':identifier,'vote_url':'/'+identifier,'screen_url':'/tv/'+identifier},201)

    async def get_poll(self, *, context, identifier):
        return response(context.runtime,await context.runtime.repository.get(identifier,identity(context.runtime,context.request)))

    async def cast_vote(self, *, context, identifier, body):
        voter=write_identity(context)
        await context.runtime.repository.vote(identifier,body.option_id,voter)
        return response(context.runtime,await context.runtime.repository.get(identifier,voter))

class BodyLimit:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        size=0
        async def bounded():
            nonlocal size
            m=await receive();size+=len(m.get('body',b''))
            if size>4096:raise HTTPException(413,'Запрос слишком большой.')
            return m
        if int(dict(scope.get('headers',[])).get(b'content-length',b'0'))>4096:
            return await JSONResponse({'detail':'Запрос слишком большой.'},status_code=413,headers=HEADERS)(scope,receive,send)
        await self.app(scope,bounded,send)

async def start(runtime):
    if len(runtime.settings.vote_signing_secret.get_secret_value())<32:
        raise RuntimeError('VOTE_SIGNING_SECRET must contain at least 32 characters')
    runtime.repository=Repository(runtime.database)

def create_app():
    app=generated_app(http=[API()],settings_class=Settings,startup=start)
    @app.middleware('http')
    async def request_log(request, call_next):
        result = await call_next(request)
        route = getattr(request.scope.get('route'), 'path', '<unmatched>')
        if route.startswith('/api/'):
            request.app.state.runtime.logger.info('%s %s status=%s', request.method, route, result.status_code)
        return result
    app.add_middleware(BodyLimit)
    return app
