# Evaluation Report (Leakage-Safe Outer 5-Fold Nested CV)

- Sampled A rows: `2,500` (`1,649` true pairs, `920` zero-match A rows), grouped into `2,498` connected components over `(a_record_id, b_record_id)`.
- Protocol: Within every outer fold, token/city maps, inner 5-fold Stage 1 cross-fitting, Stage 2 training, and threshold selection use ONLY outer-training data. Outer-validation blocker misses are counted as false negatives.

## Seed 42
- Fold 0: t=0.55, CandRecall=0.9290, P=0.9967, R=0.9228, F1=0.9583 (zero-match FP=0/184)
- Fold 1: t=0.30, CandRecall=0.9343, P=0.9939, R=0.9257, F1=0.9586 (zero-match FP=1/174)
- Fold 2: t=0.37, CandRecall=0.9061, P=0.9803, R=0.9030, F1=0.9401 (zero-match FP=2/181)
- Fold 3: t=0.62, CandRecall=0.9379, P=0.9934, R=0.9348, F1=0.9632 (zero-match FP=1/193)
- Fold 4: t=0.34, CandRecall=0.9474, P=0.9871, R=0.9443, F1=0.9652 (zero-match FP=2/188)
- **Seed 42 Aggregate**: CandRecall=0.9309, P=0.9903, R=0.9260, F1=0.9571 (TP=1527, FP=15, zero-match FP=6/920)

## Seed 123
- Fold 0: t=0.20, CandRecall=0.9446, P=0.9935, R=0.9446, F1=0.9685 (zero-match FP=0/190)
- Fold 1: t=0.43, CandRecall=0.9162, P=0.9935, R=0.9102, F1=0.9500 (zero-match FP=1/178)
- Fold 2: t=0.65, CandRecall=0.9189, P=0.9903, R=0.9159, F1=0.9516 (zero-match FP=1/188)
- Fold 3: t=0.60, CandRecall=0.9290, P=0.9901, R=0.9259, F1=0.9569 (zero-match FP=2/183)
- Fold 4: t=0.31, CandRecall=0.9459, P=0.9968, R=0.9369, F1=0.9659 (zero-match FP=0/181)
- **Seed 123 Aggregate**: CandRecall=0.9309, P=0.9929, R=0.9266, F1=0.9586 (TP=1528, FP=11, zero-match FP=4/920)

## Seed 999
- Fold 0: t=0.26, CandRecall=0.9503, P=0.9871, R=0.9472, F1=0.9667 (zero-match FP=4/190)
- Fold 1: t=0.48, CandRecall=0.9192, P=0.9935, R=0.9192, F1=0.9549 (zero-match FP=0/178)
- Fold 2: t=0.27, CandRecall=0.9370, P=0.9820, R=0.9370, F1=0.9589 (zero-match FP=1/171)
- Fold 3: t=0.30, CandRecall=0.9344, P=0.9771, R=0.9344, F1=0.9553 (zero-match FP=2/194)
- Fold 4: t=0.48, CandRecall=0.9136, P=0.9966, R=0.9105, F1=0.9516 (zero-match FP=0/187)
- **Seed 999 Aggregate**: CandRecall=0.9309, P=0.9871, R=0.9297, F1=0.9575 (TP=1533, FP=20, zero-match FP=7/920)

## 3-Seed Aggregate (Seeds 42, 123, 999)
- **Mean**: CandRecall=`0.9309`, Precision=`0.9901`, Recall=`0.9274`, F1=`0.9577` (F1 range `[0.9571, 0.9586]`)

## Held-Out Robustness (Evaluated Strictly on Seed 42 Outer Validation Folds)
- **Corrupted registers (15% name typos, 20% dropped city/address)**: CandRecall=`0.8678`, P=`0.9902`, R=`0.8587`, F1=`0.9198` (drop vs Seed 42 clean: `-0.0373`)
- **Blanked `registry_ref` in both raw registers**: CandRecall=`0.9236`, P=`0.9902`, R=`0.9187`, F1=`0.9531` (drop vs Seed 42 clean: `-0.0039`)

_Completed in 656.3s._
