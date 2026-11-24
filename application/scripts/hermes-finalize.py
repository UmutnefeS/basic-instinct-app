import sys,importlib.util, pathlib
home=pathlib.Path.home();root=home/'src/basic-instinct'
spec=importlib.util.spec_from_file_location('delivery',root/'apps/api/app/agent/hermes_delivery.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
m.build_manifest(home/'hermes-work'/sys.argv[1],root/'jobs',sys.argv[1],int(sys.argv[2]))
