from diag import *
r(run(),'as it is')
print('STOP width');[r(run(stopm=x),f'stop x{x}') for x in(.5,.7,.85,1.2,1.5)]
print('TRAIL');[r(run(trail=x),f'trail {x} ATR') for x in(2,3,4,6,8,None)]
print('ENTRY later');[r(run(delay=x),f'{x} min later') for x in(2,5,10)]
print('ENTRY on give-back');[r(run(pull=x),f'wait {x} ATR back') for x in(.3,.6,1.,1.5)]
print('STRIKE');[r(run(itm=x),f'{x} strikes ITM') for x in(4,3,1,0,-2)]
print('BREAKEVEN/LOCK');[r(run(be=x),f'breakeven at {x}R') for x in(.5,1,1.5)];[r(run(lock=x),f'lock {x}') for x in((1,.3),(1,.5),(2,.5),(2,.7),(3,.7))]
print('TARGET');[r(run(target=x),f'target {x}R') for x in(1,2,3,4)]
print('ADD to winners');[r(run(pyr=x),f'add {x}') for x in((.5,1),(.5,2),(1,1),(1,2),(1,3),(1.5,1),(1.5,2),(2,1))]
print('CUT');[r(run(cut=x),f'cut {x}') for x in(0,.5,.7,1.5)]
print('TRADES a day');[r(run(mx=x),f'{x}') for x in(1,3,4)]
print('SIZE');[r(run(risk=x),f'plan {x}') for x in(5000,10000)]
