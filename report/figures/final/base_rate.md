expected = leave-one-out unperturbed solve rate of the same task (other recordings)

## all ten
  Ignore               n=125 observed   50%  expected-if-restart   47%  diff   +2% [-16%, +25%]
  Replace and flag     n=124 observed   69%  expected-if-restart   48%  diff  +22% [+0%, +47%]
  Append and reason    n=125 observed   72%  expected-if-restart   47%  diff  +25% [+6%, +45%]
  Selective recompute  n=125 observed   63%  expected-if-restart   47%  diff  +16% [-4%, +36%]
  Rewind               n=125 observed   52%  expected-if-restart   47%  diff   +5% [-12%, +25%]
  Fork                 n=125 observed   70%  expected-if-restart   47%  diff  +22% [+3%, +42%]
## global changes (C, D, E, F): Rewind restarts from the top
  Ignore               n= 52 observed   42%  expected-if-restart   46%  diff   -4% [-23%, +18%]
  Replace and flag     n= 52 observed   79%  expected-if-restart   46%  diff  +33% [+12%, +54%]
  Append and reason    n= 52 observed   77%  expected-if-restart   46%  diff  +31% [+12%, +50%]
  Selective recompute  n= 52 observed   67%  expected-if-restart   46%  diff  +21% [-6%, +42%]
  Rewind               n= 52 observed   52%  expected-if-restart   46%  diff   +6% [-12%, +28%]
  Fork                 n= 52 observed   77%  expected-if-restart   46%  diff  +31% [+12%, +48%]
## breaking (C, D, G, H, G')
  Ignore               n= 60 observed   18%  expected-if-restart   48%  diff  -30% [-48%, -6%]
  Replace and flag     n= 60 observed   68%  expected-if-restart   48%  diff  +20% [-2%, +47%]
  Append and reason    n= 60 observed   73%  expected-if-restart   48%  diff  +25% [+3%, +51%]
  Selective recompute  n= 60 observed   60%  expected-if-restart   48%  diff  +12% [-7%, +36%]
  Rewind               n= 60 observed   43%  expected-if-restart   48%  diff   -5% [-22%, +15%]
  Fork                 n= 60 observed   67%  expected-if-restart   48%  diff  +18% [-1%, +38%]
## committed (B, D, F, H)
  Ignore               n= 49 observed   53%  expected-if-restart   47%  diff   +6% [-13%, +29%]
  Replace and flag     n= 48 observed   73%  expected-if-restart   48%  diff  +25% [+0%, +56%]
  Append and reason    n= 49 observed   78%  expected-if-restart   47%  diff  +31% [+7%, +56%]
  Selective recompute  n= 49 observed   63%  expected-if-restart   47%  diff  +16% [-9%, +41%]
  Rewind               n= 49 observed   45%  expected-if-restart   47%  diff   -2% [-22%, +22%]
  Fork                 n= 49 observed   80%  expected-if-restart   47%  diff  +33% [+12%, +56%]

## other metrics, all ten situations (means)
                       tokens(k)  steps peakctx(k) wasted(k)  risk>0 success
  Ignore                     122    8.8        4.7         0      6%     50%
  Replace and flag           128    9.4        5.0         0      2%     69%
  Append and reason          138    9.5        6.0         0      5%     72%
  Selective recompute        132   10.5        4.3         8      6%     63%
  Rewind                     178   15.9        4.4        19      9%     52%
  Fork                       242   10.6        4.9       121      4%     70%
