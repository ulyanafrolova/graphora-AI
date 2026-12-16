| group | runs | exact | f1 | precision | recall | unsupported | invented | no_answer | tool_calls | seconds | tokens_in | tokens_out |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| graphora | 12 | 8 | 0.741 | 0.7 | 0.68 | 0 | 0 | 3 | 1.667 | 199.117 | 5382.583 | 2779.917 |
| grep | 12 | 4 | 0.445 | 0.41 | 0.35 | 5 | 5 | 5 | 2.917 | 333.975 | 5027.583 | 4675.167 |

| kind | graphora exact | graphora F1 | grep exact | grep F1 |
|---|---:|---:|---:|---:|
| cycles | 1/1 | 1.0 | 0/1 | 0.0 |
| definition | 2/2 | 1.0 | 1/2 | 0.5 |
| dependencies | 1/2 | 0.5 | 0/2 | 0.606 |
| dependents | 2/2 | 1.0 | 1/2 | 0.5 |
| impact | 0/3 | 0.296 | 0/3 | 0.042 |
| reaches | 2/2 | 1.0 | 2/2 | 1.0 |

| question | kind | graphora F1 | graphora s | graphora calls | grep F1 | grep s | grep calls |
|---|---|---:|---:|---:|---:|---:|---:|
| q01 | dependents | 1.0 | 116.5 | 1.0 | 1.0 | 401.2 | 2.0 |
| q02 | dependents | 1.0 | 104.8 | 1.0 | 0.0 | 327.9 | 2.0 |
| q03 | dependencies | 0.0 | 364.0 | 2.0 | 0.462 | 396.9 | 2.0 |
| q04 | dependencies | 1.0 | 227.3 | 2.0 | 0.75 | 361.6 | 1.0 |
| q05 | impact | 0.0 | 330.9 | 4.0 | 0.0 | 457.0 | 11.0 |
| q06 | impact | 0.0 | 326.2 | 2.0 | 0.0 | 370.7 | 4.0 |
| q07 | impact | 0.889 | 207.0 | 1.0 | 0.125 | 374.6 | 2.0 |
| q08 | cycles | 1.0 | 294.5 | 3.0 | 0.0 | 363.5 | 2.0 |
| q09 | definition | 1.0 | 34.9 | 1.0 | 1.0 | 157.1 | 1.0 |
| q10 | definition | 1.0 | 40.0 | 1.0 | 0.0 | 306.1 | 5.0 |
| q11 | reaches | 1.0 | 169.8 | 1.0 | 1.0 | 368.2 | 2.0 |
| q12 | reaches | 1.0 | 173.5 | 1.0 | 1.0 | 122.9 | 1.0 |
