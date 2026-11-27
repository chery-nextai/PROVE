"""效率实验：interactions一体化修复、评分与分析。
在PROVE根目录执行，先导出PROVE_MODEL/PROVE_BASE_URL/PROVE_API_KEY。
默认按原始提交顺序取每数据集首个矩阵实例，共2题；--limit N取每数据集前N实例。
--full表示论文原60+60题的完整配置矩阵（不是全量数据集）：budget1200实例，interactions5880实例。完整且技术/评分通过才绘Figure6/7；冒烟不绘论文曲线。
查看计划（无推理费用，不写输出）：
    .venv/bin/python experiments/efficiency/pipeline_interactions.py
冒烟（发送题目/schema/证据到模型，产生费用，只读数据库）：
    .venv/bin/python experiments/efficiency/pipeline_interactions.py --execute
完整实验（日期换为未占用日期）：
    .venv/bin/python experiments/efficiency/pipeline_interactions.py --full --date YYYY-MM-DD --execute
续跑原配置：原命令保留原--date增加--resume；拒绝覆盖，失联started请求需人工审查。
模型由实际PROVE_*配置决定，不自动固定27B；论文使用27B，运行前核对。
成功标志：pipeline.json state=completed、technical_smoke_pass=true、valid=true。
评分/统计：experiments/efficiency/interactions/；轨迹：trajectories/efficiency/interactions/。
预算矩阵需多参数身份，完整布局与边界见本目录README。资源统计仅最终任务日志，
不包含完整orphan/inflight HTTP账本；缺失tokens按未知记录，不视为零成本。
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from experiments.shared.efficiency_pipeline import main
if __name__=='__main__':main('interactions')
