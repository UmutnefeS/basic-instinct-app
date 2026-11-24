import os,json,sys
os.environ['HERMES_SAFE_MODE']='1'
os.environ['HERMES_IGNORE_USER_CONFIG']='1'
os.environ['HERMES_IGNORE_RULES']='1'
from hermes_cli.runtime_provider import resolve_runtime_provider
from run_agent import AIAgent
rt=resolve_runtime_provider(requested='nous',target_model='qwen/qwen4-max:free')
a=AIAgent(provider=rt['provider'],base_url=rt['base_url'],api_key=rt['api_key'],model='qwen/qwen4-max:free',enabled_toolsets=[],disabled_toolsets=['all'],skip_context_files=True,skip_memory=True,skip_background_review=True,save_trajectories=False,quiet_mode=True,max_iterations=1,max_tokens=150,session_db=None,fallback_model=None,cwd='/tmp',ephemeral_system_prompt='Turkce, kisa cevap ver. Hicbir aracin yok.')
print('TOOLS',len(a.tools) if hasattr(a,'tools') else 'unknown')
print('REPLY',a.chat('Yalniz GROUP_LOCAL_OK yaz.'))
