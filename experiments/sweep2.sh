#!/bin/bash
cd "$(dirname "$0")/.."; PY=.venv-mlx/bin/python
run(){ $PY experiments/qbench.py "$@" 2>&1 | grep -E "RES|Error"; }
# 速度確認：交錯重複，互相隔開，避免過熱偏向其中一組
Q=T01,T27,T45,T57,T60,T64,T66,T70,T75,T80
for k in 1 2 3; do run sp_bf16_$k '{}' $Q; sleep 15; run sp_lm8_$k '{"talker":8,"code_predictor":8}' $Q; sleep 15; run sp_lm4_$k '{"talker":4,"code_predictor":4}' $Q; sleep 15; done
run talker3 '{"talker":3}'; run pred3 '{"code_predictor":3}'; run talker2 '{"talker":2}'; run pred2 '{"code_predictor":2}'
echo SWEEPDONE
