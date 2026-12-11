from animation_mcp.core import ease,state,ident
def test_keyframes():
 assert ease(.5,"linear")==.5
 assert state([{"t":0,"x":0},{"t":1,"x":10}],.5,{"x":0})["x"]==5
 assert ident("npc").startswith("npc_")
