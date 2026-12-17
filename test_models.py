"""Run a controlled A/B with two local Q4_K_M GGUFs, without sending any data out."""
import sys,json,statistics
from pathlib import Path
import generation
from test_performance import limit_cpu

PUBLIC=[
 ('meeting','meeting','原本想周五就正式发布，不过今天没有通过这个建议。现在确定的只有先完成内部测试，采用本地部署方案。测试报告交给小王，由小王周五前提交。小李负责更新使用说明，明天下午完成。上线时间还没定，等下次开会再讨论。'),
 ('condition','lesson','在实验台上，我们这个控制器呢，每隔两秒读取一次温度。注意，刚超过三十度一次并不报警。必须连续三次读数都超过三十度才报警。要是中途有一次等于三十度，或者说低于三十度，那之前累计的次数就全部清零。大家不要把超过听成大于等于。'),
 ('revision','meeting','上次说老陈做前端，这回人员调整了，老陈只负责接口联调，周三之前完成。前端改由小周负责，周四交付。预算原来提了两万元，但这只是提案，今天没有表决通过。大家一致同意先在校内试用，不对外发布。'),
 ('cause','lesson','刚才两次实验我们都用了同一个弹簧，拉伸的距离是一样的。第一次挂一个小球，第二次把小球换成质量更大的。我们看到第二次小球来回运动一次用的时间更久。这里要注意，不能说是弹簧变软了，弹簧我们没有换。变化的因素是小球的质量。')]
def full_video(base,subtitle,mode):
    import sqlite3,threading,tempfile,speech
    from contextlib import closing
    from unittest.mock import patch
    cues=speech.parse(Path(subtitle).read_bytes(),float('inf'))
    data=dict(id='benchmark',mode=mode,chapters=[],rows=[])
    for size,sha in [('0.5','74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db'),('1.5',generation.HASH)]:
        model=base/(size+'.gguf')
        with tempfile.TemporaryDirectory() as tmp,patch.multiple(generation,EXE=base/'runtime/llama-completion.exe',
                MODEL=model,HASH=sha,available=model.is_file,checked=None):
            path=Path(tmp)/'test.db'
            with closing(sqlite3.connect(path)) as db,db:
                db.execute('CREATE TABLE library(id TEXT PRIMARY KEY)')
                db.execute('INSERT INTO library VALUES (?)',(data['id'],))
                generation.setup(db)
            out=generation.generate(path,data,cues,-1,threading.Event(),lambda *a:print(*a,flush=True))
            out['model']='Qwen2.5 '+size+'B · Q4_K_M'
            yield out

if __name__=='__main__':
    base=Path(sys.argv[1])
    cpus=limit_cpu()
    if '--long' in sys.argv:
        runs=list(full_video(base,sys.argv[sys.argv.index('--long')+1],'meeting' if '--meeting' in sys.argv else 'lesson'))
        Path(sys.argv[2]).write_text(json.dumps(runs,ensure_ascii=False,indent=2),'utf8')
        sys.exit(0)
    cases=PUBLIC
    runs=[]
    if '--resume' in sys.argv:runs=json.loads(Path(sys.argv[2]).read_text('utf8'))
    for i,(name,mode,text) in enumerate(cases):
        for size in (['0.5','1.5'] if i%2==0 else ['1.5','0.5']):
            if any(x['size']==size and x['name']==name for x in runs):continue
            answer=generation.run(base/'runtime/llama-completion.exe',base/(size+'.gguf'),text,mode)
            result=dict(size=size,name=name,chars=len(text),cpu=cpus,**answer)
            print(json.dumps(result,ensure_ascii=False),flush=True)
            runs.append(result)
            if len(sys.argv)>2:
                Path(sys.argv[2]).write_text(json.dumps(runs,ensure_ascii=False,indent=2),'utf8')

