import asyncio
import os
import secrets
from pathlib import Path
import pytest
import httpx
from alembic import command
from alembic.config import Config

@pytest.mark.asyncio
async def test_complete_voting_scenario(monkeypatch):
    url=os.environ.get('VOTE_TEST_DATABASE_URL')
    if not url:
        # Unit/contract checks run in the Platform build; integration runs locally on an isolated DB.
        pytest.skip('VOTE_TEST_DATABASE_URL is required for PostgreSQL integration')
    assert 'vote_test' in url, 'Only the isolated vote_test database is allowed'
    monkeypatch.setenv('DATABASE_URL',url)
    monkeypatch.setenv('VOTE_SIGNING_SECRET',secrets.token_hex(32))
    monkeypatch.setenv('VOTE_ORIGIN','http://vote.test')
    monkeypatch.setenv('OBSERVABILITY_ENABLED','false')
    root=Path(__file__).resolve().parents[1]
    cfg=Config()
    cfg.set_main_option('script_location',str(root/'services/backend/generated/migrations'))
    cfg.set_main_option('version_locations',str(root/'services/backend/migrations/versions'))
    await asyncio.to_thread(command.upgrade,cfg,'head')
    from application import create_app
    app=create_app()
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://vote.test') as a, httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://vote.test') as b:
            assert (await a.get('/api/session')).status_code==200
            assert (await b.get('/api/session')).status_code==200
            created=await a.post('/api/polls',json={'question':'Какой формат выбираем?','options':['Доклад','Обсуждение']})
            assert created.status_code==201, created.text
            p=created.json()['id']
            result=(await b.get('/api/polls/'+p)).json()
            assert result['total']==0 and result['selected'] is None
            assert result['results_refresh_ms']==100
            voted=await b.post('/api/polls/'+p+'/votes',json={'option_id':1})
            assert voted.status_code==200 and voted.json()['total']==1
            assert voted.json()['selected']==1
            assert (await a.get('/api/polls/'+p)).json()['total']==1
            print('Complete create -> read -> vote -> live results scenario passed')

            # Only after the complete scenario: isolation, repeated and parallel votes.
            second=await a.post('/api/polls',json={'question':'Другой опрос','options':['A','B','C']})
            q=second.json()['id']
            assert (await b.get('/api/polls/'+q)).json()['total']==0
            repeat=await b.post('/api/polls/'+p+'/votes',json={'option_id':0})
            assert repeat.json()['selected']==1 and repeat.json()['total']==1
            assert (await b.get('/api/polls/'+p)).json()['selected']==1
            assert (await a.post('/api/polls/'+p+'/votes',json={'option_id':2})).status_code==404
            parallel=await asyncio.gather(*[a.post('/api/polls/'+p+'/votes',json={'option_id':i%2}) for i in range(12)])
            assert all(x.status_code==200 for x in parallel)
            assert (await b.get('/api/polls/'+p)).json()['total']==2
            assert (await b.get('/api/polls/'+q)).json()['total']==0
            assert (await b.post('/api/polls/'+q+'/votes',json={'option_id':2})).json()['total']==1
            assert (await b.get('/api/polls/'+p)).json()['total']==2
            assert (await a.post('/api/polls',json={'question':' ','options':['A','B']})).status_code==422
            assert (await a.post('/api/polls',json={'question':'X','options':[' A ','a']})).status_code==422
            assert (await a.post('/api/polls',json={'question':'X','options':['A']})).status_code==422
            assert (await a.post('/api/polls',json={'question':'X','options':['A'*101,'B']})).status_code==422
            assert (await a.post('/api/polls',json={'question':'X','options':['A','B']},headers={'Origin':'https://elsewhere.test'})).status_code==403
            assert (await a.post('/api/polls',content='x'*5000,headers={'Content-Type':'application/json'})).status_code==413
            assert 'voter_id' not in (await a.get('/api/polls/'+p)).text
            assert (await a.get('/api/polls')).status_code==405
            assert (await a.delete('/api/polls/'+p)).status_code==405
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://vote.test') as c:
                assert (await c.post('/api/polls/'+p+'/votes',json={'option_id':0})).status_code==401
                c.cookies.set('vote_browser','forged.signature')
                assert (await c.post('/api/polls/'+p+'/votes',json={'option_id':0})).status_code==401
            for i in range(8):
                assert (await a.post('/api/polls',json={'question':'Rate limit','options':['A','B']})).status_code==201
            assert (await a.post('/api/polls',json={'question':'Rate limit','options':['A','B']})).status_code==429

def test_contract_and_config():
    from generated.api.polls.create_poll import Request
    from generated.config import VoteConfig
    from pydantic import ValidationError
    assert VoteConfig().results_refresh_ms==100
    assert VoteConfig(results_refresh_ms=3000).results_refresh_ms==3000
    with pytest.raises(ValidationError):VoteConfig(results_refresh_ms=99)
    with pytest.raises(ValidationError):Request(question='X',options=['A'])
    with pytest.raises(ValidationError):Request(question='X',options=['A','B'],owner='forged')
