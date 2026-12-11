expected = leave-one-out unperturbed solve rate of the same task (other recordings)

## all ten
  Ignore               n= 85 observed   51%  expected-if-restart   56%  diff   -6% [-30%, +31%]
  Replace and flag     n= 85 observed   78%  expected-if-restart   56%  diff  +21% [-4%, +56%]
  Append and reason    n= 85 observed   82%  expected-if-restart   56%  diff  +26% [-4%, +69%]
  Selective recompute  n= 85 observed   64%  expected-if-restart   56%  diff   +7% [-14%, +41%]
  Rewind               n= 85 observed   51%  expected-if-restart   56%  diff   -6% [-17%, +11%]
  Fork                 n= 85 observed   69%  expected-if-restart   56%  diff  +13% [-12%, +50%]
## global changes (C, D, E, F): Rewind restarts from the top
  Ignore               n= 36 observed   42%  expected-if-restart   56%  diff  -14% [-43%, +29%]
  Replace and flag     n= 36 observed   83%  expected-if-restart   56%  diff  +28% [+5%, +64%]
  Append and reason    n= 36 observed   89%  expected-if-restart   56%  diff  +33% [+9%, +71%]
  Selective recompute  n= 36 observed   69%  expected-if-restart   56%  diff  +14% [-7%, +43%]
  Rewind               n= 36 observed   50%  expected-if-restart   56%  diff   -6% [-23%, +18%]
  Fork                 n= 36 observed   81%  expected-if-restart   56%  diff  +25% [-2%, +68%]
## breaking (C, D, G, H, G')
  Ignore               n= 40 observed   18%  expected-if-restart   57%  diff  -40% [-67%, -3%]
  Replace and flag     n= 40 observed   70%  expected-if-restart   57%  diff  +12% [-21%, +50%]
  Append and reason    n= 40 observed   78%  expected-if-restart   57%  diff  +20% [-13%, +69%]
  Selective recompute  n= 40 observed   55%  expected-if-restart   57%  diff   -2% [-24%, +31%]
  Rewind               n= 40 observed   55%  expected-if-restart   57%  diff   -2% [-22%, +19%]
  Fork                 n= 40 observed   55%  expected-if-restart   57%  diff   -2% [-25%, +33%]
## committed (B, D, F, H)
  Ignore               n= 33 observed   67%  expected-if-restart   55%  diff  +12% [-14%, +48%]
  Replace and flag     n= 33 observed   88%  expected-if-restart   55%  diff  +33% [+10%, +69%]
  Append and reason    n= 33 observed   85%  expected-if-restart   55%  diff  +30% [+6%, +63%]
  Selective recompute  n= 33 observed   73%  expected-if-restart   55%  diff  +18% [-11%, +57%]
  Rewind               n= 33 observed   45%  expected-if-restart   55%  diff   -9% [-18%, +7%]
  Fork                 n= 33 observed   85%  expected-if-restart   55%  diff  +30% [+8%, +64%]

## other metrics, all ten situations (means)
                       tokens(k)  steps peakctx(k) wasted(k)  risk>0 success
  Ignore                      58    7.0        3.7         0      4%     51%
  Replace and flag            66    7.9        4.0         0      7%     78%
  Append and reason           73    8.1        5.0         0      8%     82%
  Selective recompute         72    9.6        3.7         3      6%     64%
  Rewind                      90   13.7        3.6         8      5%     51%
  Fork                       115    8.8        4.0        53      2%     69%
