import hashlib
import secrets
import time
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from fastapi import HTTPException

metadata = sa.MetaData()
polls = sa.Table('polls', metadata,
    sa.Column('id', sa.String(10), primary_key=True),
    sa.Column('question', sa.String(180), nullable=False),
    sa.Column('created_at', sa.BigInteger, nullable=False))
options = sa.Table('poll_options', metadata,
    sa.Column('poll_id', sa.String(10), sa.ForeignKey('polls.id'), primary_key=True),
    sa.Column('id', sa.Integer, primary_key=True),
    sa.Column('text', sa.String(100), nullable=False))
votes = sa.Table('votes', metadata,
    sa.Column('poll_id', sa.String(10), primary_key=True),
    sa.Column('voter_id', sa.String(64), primary_key=True),
    sa.Column('option_id', sa.Integer, nullable=False),
    sa.ForeignKeyConstraint(['poll_id','option_id'], ['poll_options.poll_id','poll_options.id']))
limits = sa.Table('create_limits', metadata,
    sa.Column('key', sa.String(64), primary_key=True),
    sa.Column('window', sa.BigInteger, nullable=False),
    sa.Column('count', sa.Integer, nullable=False))

class Repository:
    def __init__(self, db): self.db = db

    async def create(self, question, answers, voter, peer):
        identifier = secrets.token_urlsafe(8)[:10]
        window = int(time.time()) // 60
        async with self.db.transaction() as conn:
            for key, maximum in [(voter,10),(hashlib.sha256(('peer:'+peer).encode()).hexdigest(),120)]:
                stmt=insert(limits).values(key=key,window=window,count=1)
                stmt=stmt.on_conflict_do_update(index_elements=[limits.c.key],set_={
                    'window':window,'count':sa.case((limits.c.window==window,limits.c.count+1),else_=1)}).returning(limits.c.count)
                if (await conn.execute(stmt)).scalar_one()>maximum:
                    raise HTTPException(429,'Слишком много опросов. Попробуйте через минуту.')
            await conn.execute(polls.insert().values(id=identifier,question=question,created_at=int(time.time())))
            await conn.execute(options.insert(),[dict(poll_id=identifier,id=i,text=v) for i,v in enumerate(answers)])
            # Keep only recent rate-limit records, with a bounded indexed workload.
            await conn.execute(limits.delete().where(limits.c.window<window-2))
        return identifier

    async def get(self, identifier, voter):
        async with self.db.transaction() as conn:
            # One SQL statement gives a consistent count and selected option snapshot.
            counts=sa.select(votes.c.poll_id,votes.c.option_id,sa.func.count().label('count')).where(votes.c.poll_id==identifier).group_by(votes.c.poll_id,votes.c.option_id).subquery()
            chosen=sa.select(votes.c.option_id).where(votes.c.poll_id==identifier,votes.c.voter_id==voter).scalar_subquery()
            query=sa.select(polls.c.question,options.c.id,options.c.text,sa.func.coalesce(counts.c.count,0).label('count'),chosen.label('selected')).select_from(polls.join(options,options.c.poll_id==polls.c.id).outerjoin(counts,sa.and_(counts.c.poll_id==options.c.poll_id,counts.c.option_id==options.c.id))).where(polls.c.id==identifier).order_by(options.c.id)
            rows=(await conn.execute(query)).mappings().all()
        if not rows: raise HTTPException(404,'Опрос не найден. Проверьте ссылку.')
        return dict(id=identifier,question=rows[0]['question'],options=[dict(id=x['id'],text=x['text'],count=x['count']) for x in rows],total=sum(x['count'] for x in rows),selected=rows[0]['selected'])

    async def vote(self, identifier, option, voter):
        async with self.db.transaction() as conn:
            exists=(await conn.execute(sa.select(options.c.id).where(options.c.poll_id==identifier,options.c.id==option))).first()
            if not exists: raise HTTPException(404,'Вариант этого опроса не найден.')
            await conn.execute(insert(votes).values(poll_id=identifier,voter_id=voter,option_id=option).on_conflict_do_nothing(index_elements=[votes.c.poll_id,votes.c.voter_id]))
