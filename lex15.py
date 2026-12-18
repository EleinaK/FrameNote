import re
LEX=[
(r'(?<![a-z])n(?:avi?\s*(?:cat|ca|卡)|aveca|avi凯特)(?![a-z])','Navicat'),
(r'(?<![a-z])(?:my\s*(?:sql?|sl|ci(?:rclerl|l)|cyc(?:l+e?|lq)|cqcl|ciq))(?![a-z])','MySQL'),
(r'(?<![a-z])(?:scle|scl|sql?|s口|ciq|cyc(?:l+e?)|so(?=9[29]))(?![a-z])','SQL'),
(r'(?:迪|低|抵|笛|地|[dD][Ee]?c?)\s*卡尔(?:乘[积绩机级]|成[绩机级]|形成机)','笛卡尔乘积'),
(r'(?<![a-z])(?:old by|order by)(?![a-z])','ORDER BY'),
(r'(?<![a-z])(?:off\s*set|offside)(?![a-z])','OFFSET'),
(r'(?<![a-z])(?:com{1,2}it)(?![a-z])','COMMIT'),
(r'(?<![a-z])(?:ro(?:w|ll)? ?back)(?![a-z])','ROLLBACK'),
(r'(?<![a-z])(?:start transaction)(?![a-z])','START TRANSACTION'),
(r'(?<![a-z])aler table(?![a-z])','ALTER TABLE'),
(r'(?<![a-z])(?:cross\s*join)(?![a-z])','CROSS JOIN'),
(r'(?<![a-z])limit(?![a-z])','LIMIT')]
def norm(s,title):
    for pattern,replace in LEX:s=re.sub(pattern,replace,s,flags=re.I)
    if '事务' in title:s=s.replace('事物','事务').replace('显示事务','显式事务').replace('隐视事务','隐式事务')
    if '连接' in title or '多表' in title:s=s.replace('链接','连接')
    return s
