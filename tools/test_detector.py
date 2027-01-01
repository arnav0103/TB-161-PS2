"""python tools/test_detector.py : behaviour that must never break"""
import os, random, sys, time
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H,os.path.dirname(H)]
import generator as gen, detector as det
M=det.load(os.path.join(os.path.dirname(H),'models','model.json')); ok=True
def check(n,c):
    global ok; ok&=bool(c); print('pass' if c else 'FAIL',n)
rows,lab=gen.make(5001); a=det.detect(rows,M); R=random.Random(1); s=rows[:]; R.shuffle(s); b=dict(zip((r['application_id'] for r in s),det.detect(s,M)))
check('row order does not matter',all(b[r['application_id']]==x for r,x in zip(rows,a)))
check('scores between 0 and 1',all(0<=x<=1 for x,_ in a))
L=dict(lab)
for m in (300,450,494):
    q=[dict(r) for r in rows]; h=[r for r in q if r['application_id'] not in L][:m]
    for i,r in enumerate(h): r.update(payout_account_hash='same',ifsc='SBIN0000001',ts='2026-08-%02dT%02d:%02d:00'%(10+i%2,i%24,i%60))
    o=dict(zip((r['application_id'] for r in q),det.detect(q,M))); g=[o[r['application_id']][1] for r in h]; check('one ring of %d is found whole'%m,max(map(g.count,set(g)))>=.9*m and max(set(g),key=g.count)!='')
q=[dict(r) for r in rows[:400]]; q[0]['dob']='';q[1]['ts']='';q[2]['amount']='5,000';q[3].update(name='',device_id='',sim_hash='');q[4]['ts']='1969-12-01T10:00:00';q[5]['name']='...'
check('damaged fields do not stop the run',len(det.detect(q,M))==400)
q=[dict(r) for r in rows]; [r.update(amount=r['amount']+R.choice(['','.0','.00'])) for r in q]; check('5000 and 5000.00 are the same amount',det.detect(q,M)==a)
check('one row, two rows',[len(det.detect(rows[:k],M)) for k in (1,2)]==[1,2])
for n,f in (('one phone x2,000, same person',lambda r:r.update(device_id='x',name='A B',dob='1990-01-01')),('one branch, PIN, amount, birthday, time',lambda r:r.update(ifsc='SBIN0000001',pin_code='781039',amount='5000',dob='1990-01-01',ts='2026-08-10T10:00:00'))):
    q=[dict(r) for r in rows]; [f(r) for r in (q[:2000] if '2,000' in n else q)]; t=time.time(); det.detect(q,M); t=time.time()-t; check('%s: %.0f s'%(n,t),t<240)
print('ALL PASSED' if ok else 'SOMETHING FAILED'); sys.exit(not ok)
