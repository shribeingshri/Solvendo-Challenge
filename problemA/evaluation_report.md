# Evaluation Report

## 1. Candidate Recall
- Candidate recall on sampled A rows: 1548 / 1649 = 0.9388

## 2. Nested 5-Fold CV (Threshold tuned on 4 folds, evaluated on 5th)
- Fold 0: t=0.56, Precision=0.9905, Recall=0.9515, F1=0.9706
- Fold 1: t=0.53, Precision=0.9871, Recall=0.9591, F1=0.9729
- Fold 2: t=0.53, Precision=1.0000, Recall=0.9277, F1=0.9625
- Fold 3: t=0.27, Precision=0.9645, Recall=0.9088, F1=0.9358
- Fold 4: t=0.53, Precision=0.9843, Recall=0.9315, F1=0.9572
- **Nested CV Mean**: Precision=0.9853, Recall=0.9357, F1=0.9598

## 3. Unmatched-Row Check (920 sampled A rows with 0 true matches)
- Sampled A rows with 0 true matches that received >=1 false positive prediction: 6 / 920 (0.65%)
- Total false positive pairs on zero-match A rows: 6

## 4. Robustness Check (Corrupted A & B: 15% name typos, 20% dropped city/address)
- Corrupted Precision=0.9946, Recall=0.8981, F1=0.9439 (F1 drop vs nested CV: +0.0159)