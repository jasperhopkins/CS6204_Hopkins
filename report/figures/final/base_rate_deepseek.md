expected = leave-one-out unperturbed solve rate of the same task (other recordings)

## all ten
  Ignore               n=152 observed   72%  expected-if-restart   74%  diff   -3% [-17%, +12%]
  Replace and flag     n=152 observed   93%  expected-if-restart   74%  diff  +18% [+1%, +35%]
  Append and reason    n=152 observed   95%  expected-if-restart   74%  diff  +20% [+7%, +34%]
  Selective recompute  n=152 observed   85%  expected-if-restart   74%  diff  +11% [-5%, +26%]
  Rewind               n=151 observed   81%  expected-if-restart   74%  diff   +7% [-9%, +24%]
  Fork                 n=152 observed   91%  expected-if-restart   74%  diff  +16% [+2%, +31%]
## global changes (C, D, E, F): Rewind restarts from the top
  Ignore               n= 64 observed   58%  expected-if-restart   75%  diff  -17% [-31%, -3%]
  Replace and flag     n= 64 observed  100%  expected-if-restart   75%  diff  +25% [+6%, +44%]
  Append and reason    n= 64 observed  100%  expected-if-restart   75%  diff  +25% [+6%, +44%]
  Selective recompute  n= 64 observed   92%  expected-if-restart   75%  diff  +17% [-2%, +38%]
  Rewind               n= 64 observed   88%  expected-if-restart   75%  diff  +12% [-8%, +33%]
  Fork                 n= 64 observed   98%  expected-if-restart   75%  diff  +23% [+6%, +41%]
## breaking (C, D, G, H, G')
  Ignore               n= 72 observed   50%  expected-if-restart   74%  diff  -24% [-37%, -10%]
  Replace and flag     n= 72 observed   89%  expected-if-restart   74%  diff  +15% [-1%, +32%]
  Append and reason    n= 72 observed   89%  expected-if-restart   74%  diff  +15% [+4%, +29%]
  Selective recompute  n= 72 observed   76%  expected-if-restart   74%  diff   +3% [-12%, +20%]
  Rewind               n= 72 observed   76%  expected-if-restart   74%  diff   +3% [-15%, +22%]
  Fork                 n= 72 observed   86%  expected-if-restart   74%  diff  +12% [+1%, +25%]
## committed (B, D, F, H)
  Ignore               n= 60 observed   82%  expected-if-restart   75%  diff   +7% [-9%, +22%]
  Replace and flag     n= 60 observed  100%  expected-if-restart   75%  diff  +25% [+7%, +43%]
  Append and reason    n= 60 observed  100%  expected-if-restart   75%  diff  +25% [+7%, +43%]
  Selective recompute  n= 60 observed   80%  expected-if-restart   75%  diff   +5% [-11%, +20%]
  Rewind               n= 59 observed   80%  expected-if-restart   75%  diff   +5% [-19%, +27%]
  Fork                 n= 60 observed   98%  expected-if-restart   75%  diff  +23% [+7%, +40%]

## other metrics, all ten situations (means)
                       tokens(k)  steps peakctx(k) wasted(k)  risk>0 success
  Ignore                      63    5.6        4.1         0      0%     72%
  Replace and flag            83    7.0        4.9         0      1%     93%
  Append and reason           76    6.2        5.4         0      0%     95%
  Selective recompute         77    7.1        4.2         5      2%     85%
  Rewind                     102   10.7        3.9        11      3%     81%
  Fork                       134    7.4        4.4        71      1%     91%
