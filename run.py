#!/usr/bin/env python3
"""PS-02 One Person, Many Phones.   python run.py --input applications.csv --output scores.csv"""
import argparse, csv, os
import detector
def main():
    a=argparse.ArgumentParser(); a.add_argument('--input',required=True); a.add_argument('--output',required=True); a=a.parse_args()
    model=detector.load(os.path.join(os.path.dirname(os.path.abspath(__file__)),'models','model.json'))
    with open(a.input,encoding='utf-8-sig',newline='') as f: rows=[{k.strip():(v or '').strip() for k,v in r.items() if k} for r in csv.DictReader(f)]
    with open(a.output,'w',encoding='utf-8',newline='') as f:
        w=csv.writer(f); w.writerow(['application_id','fraud_score','ring_id'])
        if rows:
            for r,(s,g) in zip(rows,detector.detect(rows,model)): w.writerow([r['application_id'],'%.4f'%s,g])
if __name__=='__main__': main()
