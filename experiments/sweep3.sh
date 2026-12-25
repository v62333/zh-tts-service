#!/bin/bash
cd "$(dirname "$0")/.."; PY=.venv-mlx/bin/python
run(){ $PY experiments/qbench.py "$@" 2>&1 | grep -E "RES|Error"; }
run t3_L00_06 '{"talker":4,"code_predictor":4,"layers3":[0,1,2,3,4,5,6]}'
run t3_L07_13 '{"talker":4,"code_predictor":4,"layers3":[7,8,9,10,11,12,13]}'
run t3_L14_20 '{"talker":4,"code_predictor":4,"layers3":[14,15,16,17,18,19,20]}'
run t3_L21_27 '{"talker":4,"code_predictor":4,"layers3":[21,22,23,24,25,26,27]}'
run lm4_pred3 '{"talker":4,"code_predictor":3}'
echo SWEEPDONE
