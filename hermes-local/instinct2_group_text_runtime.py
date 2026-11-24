import os
os.environ['HERMES_SAFE_MODE']='1'
os.environ['HERMES_IGNORE_USER_CONFIG']='1'
os.environ['HERMES_IGNORE_RULES']='1'
from toolsets import create_custom_toolset,resolve_toolset
create_custom_toolset('group_text_only','Text only. No tools.',tools=[])
assert resolve_toolset('group_text_only')==set() or not resolve_toolset('group_text_only')
from hermes_cli.main import main
main()
