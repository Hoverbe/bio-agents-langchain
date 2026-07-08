from backend.src.core.llm import HelloAgentsLLM
from simple_agent import SimpleAgent
from dotenv import load_dotenv
from backend.src.agents.prompt import MASTER_AGENT_PROMPT,KNOWLEDGE_AGENT_PROMPT, AUTOMATION_AGENT_PROMPT
from backend.src.agents.bio_agent import BioAgent

# 加载环境变量
load_dotenv()
def test_agent():
    llm = SimpleAgent(name="测试Agent", llm=HelloAgentsLLM(), system_prompt=AUTOMATION_AGENT_PROMPT)
    resp = llm.run("请介绍一下你自己？")
    print("智能体的回答:", resp)

if __name__ == '__main__':
    # test_agent()
    bio_agent = BioAgent()
    resp = bio_agent.run("直接使用terminal工具的看看我现在目录所处的路径")
    print("智能体的回答:", resp)