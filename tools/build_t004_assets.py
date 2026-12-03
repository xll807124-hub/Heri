from pathlib import Path
import csv
import re

root = Path(__file__).resolve().parents[1]
plan = (root / 'docs/研发实施计划.md').read_text(encoding='utf-8')
section = plan.split('### 2.1 二级用例追溯基线', 1)[1].split('### 2.2', 1)[0]
cases = []
for line in section.splitlines():
    cells = [cell.strip() for cell in line.strip('|').split('|')]
    if len(cells) >= 5 and re.fullmatch(r'TC-[A-Z0-9-]+', cells[0]):
        cases.append(cells[:5])
assert len(cases) == 62 and len({c[0] for c in cases}) == 62

out = root / 'docs/测试资产'
out.mkdir(exist_ok=True)
with (out / 'T004-用例卡.csv').open('w', encoding='utf-8-sig', newline='') as file:
    writer = csv.writer(file)
    writer.writerow(['用例ID','需求ID','优先级','前置数据','操作顺序','故障注入','用户预期','后台预期','库存变化','资金变化','票据变化','重复执行断言','执行条件','当前结果'])
    for cid, requirement, steps, expected, _ in cases:
        priority = 'P0' if cid.startswith(('TC-BR-','TC-RT-')) else 'P1'
        writer.writerow([cid, requirement, priority,
            '隔离测试用户/员工、可追踪订单及SKU、库存/资金/票据初始快照；具体数值按SRS场景准备',
            steps, '在写入、外部回执或响应处注入超时/重复/并发；按SRS场景选择适用点',
            expected, '状态、审计、事件和异常工单与用户可见事实一致；无越权',
            '比较前后库存流水及可售/预占/实扣；非库存场景断言无变化',
            '比较订单应付、支付/退款义务及渠道流水；非资金场景断言无变化',
            '比较开票额度、蓝/红票与回执；非票据场景断言无变化',
            '同键同请求及重复回执重跑，核对响应与唯一键；不得重复扣减、出款或开票',
            '阻塞：业务接口、固定数据及正式账号尚未交付', '未执行'])

smoke = plan.split('### 6.1 S0冒烟用例集',1)[1].split('### 6.2',1)[0]
regression = plan.split('### 6.2 R0回归用例集索引',1)[1].split('### 6.3',1)[0]
(out / 'T004-S0-R0.md').write_text('''# T004 冒烟与回归基线

版本：研发计划 V2.0；需求说明书 V4.6。S0 在每次开发 L1 和定向回归后执行；R0 按模块影响面和 P0/P1/P2 选取。每次执行均记录版本、环境、输入、结果和缺陷。下面是计划原始基线，尚未执行。

## S0 冒烟集
'''+smoke+'\n## R0 回归集\n'+regression+'''
## 执行门禁

- L1：本任务功能、异常/权限/幂等、关联 R0、S0 均实际执行；P0/P1 缺陷为零。
- L2：里程碑冻结后运行范围内全部 P0/P1，逐点记录 P2 与探索，执行契约和跨模块检查及 S0。
- L3：系统冻结后运行 RT-01～23、端到端、权限、账本、性能、恢复和全量 R0。正式账号及签署阈值缺失时标阻塞。
- 失败回流原开发任务；修复后重跑原用例、联动用例和 S0。未执行或阻塞绝不计通过。
''', encoding='utf-8')

with (out / 'T004-回归执行记录.csv').open('w', encoding='utf-8-sig', newline='') as file:
    writer=csv.writer(file)
    writer.writerow(['执行记录ID','任务ID','版本/提交','环境','用例ID','优先级','输入/夹具','执行日','实际结果','状态','证据路径','缺陷ID','修复提交','复测人/日'])
    for cid,*_ in cases:
        writer.writerow(['ER-'+cid[3:],'T004','无Git版本；SRS V4.6/计划 V2.0','本地Docker技术底座',cid,'P0' if cid.startswith(('TC-BR-','TC-RT-')) else 'P1','未具备','2026-11-30','缺少业务接口/固定数据/正式账号','阻塞','','','',''])
    for i in range(1,8):
        writer.writerow([f'ER-S0-{i:02d}','T004','无Git版本','本地Docker技术底座',f'S0-{i:02d}','P0','未具备','2026-11-30','缺少业务接口/固定数据/正式账号','阻塞','','','',''])

(out / 'T004-执行说明.md').write_text('''# T004 设计与执行说明

本任务是测试资产编制，不将用例设计视为商城业务验证。依据需求 V4.6、计划 V2.0 第 2.1、6、7 节生成 62 张唯一用例卡，含 RT-01～23，并保存 S0、R0 与执行记录。用例卡中的通用故障注入、账本和重复断言是执行检查项；具体输入仍须在对应开发切片交付时固定并补齐。当前技术底座只有健康接口，尚无商城业务接口、业务夹具、正式微信商户账号，69 条业务执行记录均为阻塞，不能视为通过。

影响面：A 登录权限影响订单归属/撤权；B 商品影响购物车/快照；C 库存影响报价/履约；D 营销影响分摊/退款；E 订单影响支付；F 支付影响库存/退款；G/H 交付影响售后；I 消息影响隐私；J/K 售后退款影响库存/资金；L 票据报表影响退款/权限。切片执行时依据 R0 索引选定向集，并跑完整 S0。

T002 已由用户批准跳过，验收断言和业务政策仍待产品补签。无 Git 仓库，无法记录提交 SHA；以文档版本和文件路径记录资产版本。正式账号相关测试须等待 T009/T010，不能用模拟回执替代。
''',encoding='utf-8')
print('generated',len(cases),'cases')
