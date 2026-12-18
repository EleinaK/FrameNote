"""Independent, synthetic teaching fragments for the offline lecture path."""
import unittest
from stages import prepare, review
import digest

def items(lines):
    return [dict(text=line,t=i*3,end=i*3+2,kind='字幕') for i,line in enumerate(lines)]

class Lecture(unittest.TestCase):
    def test_conditional_spans(self):
        rows=items(['大家好','现在看一次演示','可以在我的公众号里回复课程名称','如果系统尚未完成同步','就不能将设备断电','否则缓存会丢失','点个关注','下次见'])
        plan=prepare('设备维护',rows,26,[0])
        self.assertIn('否则缓存会丢失',plan['material'])
        self.assertIn('尚未完成同步',plan['material'])
        self.assertNotIn('公众号',plan['material'])

    def test_code_contradiction(self):
        rows=items(['在 Python 中定义字典。','键和值之间用引号表示对应。','用花括号包住多个键值对。'])
        plan=prepare('编程导论',rows,10,[0])
        text='字典中键和值之间用引号表示对应。'
        out=review(plan,text,True,'编程导论',rows,10)
        self.assertNotIn('用引号',out['text'])
        self.assertTrue(any(c['notes'] and c['action']=='check' for c in out['claims']))

    def test_invented_identifier(self):
        rows=items(['调用 check_input 检查传入的配置。','配置无效时，检查程序会返回错误信息。'])
        out=review(prepare('Python 调用接口',rows,9,[0]),'调用 check_input_v99 检查传入的配置。',True,'Python 调用接口',rows,9)
        self.assertNotIn('check_input_v99',out['text'])

    def test_keep_bound_to_condition(self):
        rows=items(['输入温度大于 12 · 5 且小于等于 30 时发出警报。','其它温度范围继续等待输入。'])
        out=review(prepare('传感器',rows,8,[0]),'输入温度大于12.5且小于等于30时发出警报。',True,'传感器',rows,8)
        self.assertIn('12.5',out['text'])

    def test_chapter_peak_is_at_new_concept(self):
        rows=items(['采集的是海面温度数据']*10+['下面是实践时间']+['我们要清理缺失的气压记录']*11+['第三种方法是插值估算']+['利用邻近读数插值估算']*10)
        docs=[dict(r,raw=r['text'],source='字幕') for r in rows]
        self.assertEqual([c['t'] for c in digest.lecture_sections(docs,[],100)],[0,30,66])
    def test_continuous_explanation_not_fragmented(self):
        docs=[dict(t=2*i,end=2*i+1.95,text='如果检测仪器不在运行',raw='如果检测仪器不在运行') for i in range(50)]
        self.assertEqual(len(digest.lecture_sections(docs,[],101)),1)
    def test_weak_output_brings_back_evidence(self):
        rows=items(['如果罐内压力超过限定值','就必须先打开泄压阀','否则无法安全拆卸设备','操作人员需检查管线。'])
        out=review(prepare('拆卸操作',rows,15,[0]),'操作人员需检查管线。',True,'拆卸操作',rows,15)
        self.assertIn('泄压阀',out['text'])
        self.assertIn('【讲稿',out['text'])
    def test_dont_endorse_reverse_operator(self):
        rows=items(['Python 比较表达式 x >= 3 表示下限包含 3。','较小的数会被排除。'])
        out=review(prepare('比较操作',rows,9,[0]),'Python 比较表达式 x < 3 表示下限包含 3。',True,'比较操作',rows,9)
        self.assertNotIn('x < 3',out['text'])

    def test_orphan_numeric_rule_not_presented_as_general(self):
        rows=items(['测量值在合法范围内才会执行。','如果环境湿度小于20就不允许启动。','另外需要检查温度。'])
        out=review(prepare('测量',rows,9,[0]),'如果环境湿度小于20就不允许启动。',True,'测量',rows,9)
        self.assertIn('不允许启动',out['text'])
    def test_preserve_condition_before_exception(self):
        rows=items(['如果包裹没有签收','则不能自动收款','否则会导致结算出错','还要记录状态。'])
        plan=prepare('订单',rows,14,[0])
        self.assertIn('如果包裹没有签收',plan['material'])
        self.assertIn('不能自动收款',plan['material'])
    def test_logical_disjunction_does_not_require_every_operand(self):
        rows=items(['逻辑运算符 or 表示或。','两个布尔值中只要有一个为真就返回真。'])
        out=review(prepare('逻辑运算',rows,9,[0]),'or 只有所有条件都为真才返回真。',True,'逻辑运算',rows,9)
        self.assertNotIn('只有所有条件',out['text'])

    def test_no_new_chapters_on_button_sequence(self):
        docs=[dict(t=i*3,end=i*3+2,text='然后点击第%d个按钮并输入账户信息'%i) for i in range(39)]
        self.assertEqual(len(digest.lecture_sections(docs,[],117)),1)

    def test_remove_unsupported_absolute(self):
        rows=items(['可以传入字符串作为参数。','还可以传入数字。','对象会被转成文本。'])
        out=review(prepare('Python 参数',rows,12,[0]),'传入的参数必须是字符串，不能是数字。',True,'Python 参数',rows,12)
        self.assertNotIn('必须是字符串',out['text'])
    def test_avoid_transcript_noise(self):
        rows=items(['温度升高会增加蒸发速度。','欢迎来到本期课程。','必须 # 目艮着晴亻天。','气流速度增加有利于蒸发。','风速也需要小心测量。','仪器需要保持干燥。'])
        plan=prepare('蒸发',rows,19,[0])
        self.assertNotIn('目艮',plan['material'])
    def test_no_merged_procedure_heading(self):
        rows=items(['比例尺表示图上距离与实际距离的比。','两种距离的单位要统一。'])
        out=review(prepare('比例尺',rows,8,[0]),'工作原理：比例尺表示图上距离与实际距离的比。',True,'比例尺',rows,8)
        self.assertNotIn('工作原理：',out['text'])
        self.assertIn('图上距离',out['text'])

    def test_one_walkthrough_preserves_microsteps(self):
        actions=['创建目录','用户名','输入口令','选择路径','授权','选择颜色','安装位置','偏好配置','设置语言','确定']
        docs=[dict(t=i*3,end=i*3+2,text='然后点击对应按钮' + actions[i//4]) for i in range(40)]
        self.assertEqual(len(digest.lecture_sections(docs,[],121)),1)
    def test_no_promo_and_noise_fallback(self):
        rows=items(['热量可随空气流动传播。','欢迎来到本套课程，Hello 我是小王。','必须 # 目艮着晴天，因为数值的变化会决定结果。','对流也会传递热量。','热空气随温度变化。','试试看。'])
        plan=prepare('热量',rows,19,[0])
        self.assertNotIn('欢迎来到',plan['material'])
        self.assertNotIn('目艮',plan['material'])

    def test_unrelated_demonstration_excluded_but_real_topic_kept(self):
        phrase='光在不同介质中的传播速度不同。'
        rr=items(['直流电流方向稳定。','交流电流方向随时间变化。'])
        o=review(prepare('电路',rr,7,[0]),phrase+'直流电流方向稳定。',True,'电路',rr,7)
        self.assertNotIn('介质',o['text'])
        rr=items([phrase,'发生折射时方向可能改变。'])
        o=review(prepare('光学',rr,7,[0]),phrase,True,'光学',rr,7)
        self.assertIn('介质',o['text'])

    def test_block_spurious_scope_with_code(self):
        rr=items(['在这个系统中，通道采用 A1 接口传输数据。','每次传输都要确认日志。'])
        line='通道通过 A1 接口传输数据。'
        o=review(prepare('传输',rr,7,[0]),line+'光速在不同介质中是不同的。',True,'传输',rr,7)
        self.assertNotIn('光速',o['text'])
    def test_no_misleading_quotation(self):
        rr=items(['室温在升高。','必须 # 呑呑目艮。','测量数据用于观察变化。'])
        o=review(prepare('测量',rr,10,[0]),'室温在升高。',True,'测量',rr,10)
        self.assertNotIn('目艮',o['text'])

    def test_isolate_example_in_multiline_answer(self):
        rr=items(['字符串中的不同字符对应不同的编码。','不同介面的输入会稍有不同。','转义字符可以表示换行。','字符串是表示文字的类型。'])
        line='1. **光在不同介质中的传播速度不同**：光在不同介质中的传播速度不同，这是由于光速在不同介质中是不同的。\n2. 字符串是表示文字的类型。'
        out=review(prepare('程序字符串',rr,10,[0]),line,True,'程序字符串',rr,10)
        self.assertNotIn('传播速度',out['text'])

    def test_no_unqualified_grouped_rule(self):
        rr=items(['布尔运算 and 和 or 都可以连接两个条件。','条件有一个满足即为真的规则仅适用于 or。'])
        bad='and 和 or 都可连接条件，只要有一个为真，结果就为真。'
        o=review(prepare('布尔逻辑',rr,10,[0]),bad,True,'布尔逻辑',rr,10)
        self.assertNotIn('只要有一个',o['text'])
    def test_do_not_promote_key_separator_typo(self):
        rr=items(['在 Python 中使用字典。','字典中的键与值之间用圆括号表示。'])
        bad='字典中的键与值之间用圆括号表示。'
        o=review(prepare('字典',rr,10,[0]),bad,True,'字典',rr,10)
        self.assertNotIn('圆括号',o['text'])
    def test_avoid_dangling_qualifier(self):
        from lecture_check import Screen
        src='发射器的作用是控制声波，如果接收器的输入电压出现异常'
        p=dict(s=src,raw=src,used=True,t=0,score=8,chapter=1)
        body=[]
        Screen(items([src]),'通信').supplements([p],body,[])
        self.assertFalse(body)
