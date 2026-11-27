"""Figure 1 / Introduction：回放Spider qid885的真实已记录响应。
在PROVE根目录执行（需准备Spider数据库；只读本地SQL，不调用模型、不产生推理费用）：
    .venv/bin/python experiments/case_studies/replay_intro.py
    .venv/bin/python experiments/case_studies/replay_intro.py --help
成功标志：matched=true、network_requests=0，记录响应与预期结果一致。
默认输入：trajectories/spider_885；可用 --case、--db-root 覆盖。
边界：真实历史响应不包含join-only中间提案；图中该分支是方法循环示意，不能冒充历史。
本入口只回放，不写新轨迹、不评分，不代表当前端点重新生成同样响应。
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.replay_case import main
if __name__=='__main__':main()
