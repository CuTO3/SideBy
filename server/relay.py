import asyncio as a, ssl, os, json, secrets, re, sys
from pathlib import Path
sys.path.insert(0,"/serve/service/cucl-live")
from accounts import digest
cred=Path(os.environ["CREDENTIALS_DIRECTORY"])
db=Path(os.environ["STATE_DIRECTORY"])/"users.json"
users=json.loads(db.read_text())
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(cred/"cert.pem",cred/"key.pem")
lock=a.Semaphore(2)
rooms={}
clients={}
async def send(w,s):
    w.write((s+"\n").encode())
    await a.wait_for(w.drain(),4)
async def line(r,t=60):
    return json.loads(await a.wait_for(r.readline(),t))
async def manage(name,me,msg):
    if me[0]=="host": return "FORBIDDEN"
    if msg[0]=="list":
        return json.dumps([[n,u[0]] for n,u in users.items() if me[0]=="root" or u[0]=="host"])
    op,n,role,p=msg
    if not re.fullmatch("[A-Za-z0-9_-]{2,32}",n): return "BAD_NAME"
    old=users.get(n)
    if me[0]=="admin" and (role!="host" or old and old[0]!="host"): return "FORBIDDEN"
    if op=="delete":
        if not old or old[0]=="root": return "FORBIDDEN"
        del users[n]
    elif op=="save":
        if role not in ("admin","host") and not (role=="root" and n==name=="root"): return "FORBIDDEN"
        if old and old[0]=="root" and role!="root": return "FORBIDDEN"
        if not 12<=len(p)<=128: return "BAD_PASSWORD"
        salt=secrets.token_hex(16)
        async with lock: h=await a.to_thread(digest,p,salt)
        if users.get(n) is not old or users.get(name) is not me: return "RETRY"
        users[n]=[role,salt,h]
    else: return "FORBIDDEN"
    tmp=db.with_suffix(".tmp")
    tmp.write_text(json.dumps(users))
    tmp.replace(db)
    for peer,user in list(clients.items()):
        if user==n: peer.close()
    return "DONE"
async def serve(r,w):
    room=None
    jobs=[]
    try:
        name,p=await line(r,10)
        if not isinstance(name,str) or not isinstance(p,str) or len(p)>128: return
        me=users.get(name)
        async with lock:
            h=await a.to_thread(digest,p,me[1] if me else "00"*16)
        if not me or users.get(name) is not me or not secrets.compare_digest(h,me[2]):
            await a.sleep(1)
            return await send(w,"LOGIN_FAILED")
        clients[w]=name
        await send(w,me[0])
        while True:
            msg=await line(r,1800)
            if users.get(name) is not me: return
            if msg[0] in ("H","V"): break
            await send(w,await manage(name,me,msg))
        role,code=msg
        if not re.fullmatch("[a-f0-9]{20}",code): return
        if role=="H":
            if code in rooms or any(x[2]==name for x in rooms.values()): return await send(w,"BUSY")
            peers={}
            room=(w,peers,name)
            rooms[code]=room
            await send(w,"OK")
            while True:
                header=await a.wait_for(r.readexactly(4),12)
                n=int.from_bytes(header,"big")
                if not 1<=n<=2097152: break
                body=await a.wait_for(r.readexactly(n),8)
                for peer,q in list(peers.items()):
                    if q.full(): peer.close()
                    elif body[0]==1 or getattr(peer,"ready",False):
                        peer.ready=True
                        q.put_nowait(header+body)
        else:
            if code not in rooms: return await send(w,"OFFLINE")
            host,peers,owner=rooms[code]
            if owner==name or len(peers)>=4: return await send(w,"LIMIT")
            q=a.Queue(14)
            peers[w]=q
            await send(w,"OK")
            host.write(f"JOIN {len(peers)}\n".encode())
            async def pump():
                while True:
                    w.write(await q.get())
                    await a.wait_for(w.drain(),4)
            jobs=[a.create_task(pump()),a.create_task(r.read(1))]
            await a.wait(jobs,return_when=a.FIRST_COMPLETED)
    except (ValueError,KeyError,IndexError,TypeError,OSError,TimeoutError,a.IncompleteReadError):
        pass
    finally:
        clients.pop(w,None)
        for j in jobs: j.cancel()
        if room:
            rooms.pop(code,None)
            for peer in room[1]: peer.close()
        for host,peers,_ in rooms.values():
            if peers.pop(w,None): host.write(f"COUNT {len(peers)}\n".encode())
        w.close()
        if jobs: await a.gather(*jobs,return_exceptions=True)
async def main():
    s=await a.start_server(serve,"0.0.0.0",28600,ssl=ctx,ssl_handshake_timeout=6,limit=4096)
    async with s: await s.serve_forever()
a.run(main())
