#!/bin/bash
cd "$(dirname "$0")/.."; PY=.venv-mlx/bin/python
run(){ $PY experiments/qbench.py "$@" 2>&1 | grep -E "RES|Error"; }
run bf16_a '{}'
run lm8 '{"talker":8,"code_predictor":8}'
run lm6 '{"talker":6,"code_predictor":6}'
run lm4 '{"talker":4,"code_predictor":4}'
run talker4 '{"talker":4}'
run pred4 '{"code_predictor":4}'
run dec_lin4 '{"decoder_linear":4}'
run dec_conv8 '{"decoder_conv_fake":8}'
run dec_conv4 '{"decoder_conv_fake":4}'
run bf16_b '{}'
echo SWEEPDONE
