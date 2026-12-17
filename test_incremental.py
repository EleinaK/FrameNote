"""Measure a course summary from an exported project using only a disposable database."""
import json,sqlite3,tempfile,threading,sys
from contextlib import closing
from pathlib import Path
import digest,generation
from test_performance import limit_cpu

def measure(project):
    cpu=limit_cpu()
    d=json.loads(Path(project).read_text('utf-8-sig'))
    if d.get('mode')!='lesson':raise ValueError('请选择课程 JSON')
    d['cues']=d.get('rawCues',d['cues'])
    digest.build(d,d.get('chapters') if d.get('custom') else None)
    cues=digest.visible(d,False)
    if not cues:raise ValueError('需要有字幕的课程')
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'test.db'
        with closing(sqlite3.connect(path)) as db,db:
            db.execute('CREATE TABLE library(id TEXT PRIMARY KEY)')
            db.execute('INSERT INTO library VALUES (?)',(d['id'],))
            generation.setup(db)
        def run():
            return generation.generate(path,d,cues,-1,threading.Event(),lambda *a:None)
        first=run()
        repeat=run()
        cues[0]['text']='补充第一条课堂讲解。'+cues[0]['text']
        edit=run()
        return dict(cpu=cpu,chapters=len(d['chapters']),source=first['source'],seconds=first['seconds'],
                    peakMiB=first['peakMiB'],parts=len(first['parts']),chars=len(first['text']),
                    cacheSeconds=repeat['seconds'],cacheHits=repeat['reused'],
                    editedHits=edit['reused'],editedSeconds=edit['seconds'])

if __name__=='__main__':print(json.dumps(measure(sys.argv[1]),ensure_ascii=False,indent=2))
