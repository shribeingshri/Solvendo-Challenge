# Phase 0: EDA Report

## 1. Row counts, columns, missing rates
- `register_a.csv`: 50,000 rows, columns: ['record_id', 'name', 'jurisdiction', 'city', 'address_line', 'incorporated', 'registry_ref']
- `register_b.csv`: 50,000 rows, columns: ['record_id', 'name', 'jurisdiction', 'city', 'address_line', 'incorporated', 'registry_ref']
- `sample_key.csv`: 2,569 rows, columns: ['a_record_id', 'b_record_id']

Missing rates (empty string):
| Column | A missing % | B missing % |
|---|---:|---:|
| `record_id` | 0.00% | 0.00% |
| `name` | 0.63% | 0.65% |
| `jurisdiction` | 8.29% | 8.15% |
| `city` | 22.23% | 22.23% |
| `address_line` | 54.78% | 55.02% |
| `incorporated` | 37.80% | 37.64% |
| `registry_ref` | 71.87% | 72.28% |

- Unique `record_id` in A: 50,000 / 50,000
- Unique `record_id` in B: 50,000 / 50,000

## 2. Distinct date formats in `incorporated`

### Register A
- `empty`: 18,900 (37.80%)
- `YYYY-MM-DD`: 6,246 (12.49%)
- `YYYY`: 6,219 (12.44%)
- `D Mon YYYY`: 6,203 (12.41%)
- `DD/MM or MM/DD (ambiguous)`: 5,207 (10.41%)
- `DD/MM/YYYY (unambiguous)`: 3,584 (7.17%)
- `MM/DD/YYYY (unambiguous)`: 3,514 (7.03%)
- `other (-)`: 76 (0.15%)
- `other (N/A)`: 51 (0.10%)

### Register B
- `empty`: 18,819 (37.64%)
- `YYYY-MM-DD`: 6,242 (12.48%)
- `YYYY`: 6,189 (12.38%)
- `D Mon YYYY`: 6,151 (12.30%)
- `DD/MM or MM/DD (ambiguous)`: 5,242 (10.48%)
- `DD/MM/YYYY (unambiguous)`: 3,642 (7.28%)
- `MM/DD/YYYY (unambiguous)`: 3,563 (7.13%)
- `other (N/A)`: 76 (0.15%)
- `other (-)`: 76 (0.15%)

## 3. `jurisdiction` values
- Register A: 10 unique upper codes, 0 non-uppercase variants ([]), invalid codes: []
  Top 15: [('JP', 4792), ('DE', 4682), ('AE', 4665), ('SG', 4609), ('BR', 4577), ('GB', 4546), ('US', 4534), ('NL', 4504), ('IN', 4494), ('FR', 4454)]
- Register B: 10 unique upper codes, 0 non-uppercase variants ([]), invalid codes: []
  Top 15: [('JP', 4699), ('DE', 4669), ('BR', 4666), ('FR', 4606), ('US', 4587), ('SG', 4576), ('IN', 4572), ('AE', 4542), ('GB', 4528), ('NL', 4479)]

## 4. `sample_key.csv` match count distribution
- Unique sampled A rows: 2,500
- Total positive pairs in key: 1,649
- Fraction of sampled A rows with 0 matches: 0.3680 (920/2500)
  - 0 matches: 920 (36.80%)
  - 1 matches: 1,514 (60.56%)
  - 2 matches: 63 (2.52%)
  - 3 matches: 3 (0.12%)

## 5. B-to-A multiplicity in `sample_key.csv`
- Unique B rows in key: 1,647
- B rows appearing under >1 A row: 2
  - `B001094` -> ['A005547', 'A022914']
  - `B018762` -> ['A010359', 'A020582']

## 6. 30 random matched pairs (`name_a | name_b`)
- `A038243` (IN, 04/15/1986) `Yoravi Agro Private Limited`  |  `B008759` (IN, 04/15/1986) `YORAVI AGRO PVT LTD`
- `A006872` (, ) `draoda united pigments pte ltd`  |  `B010517` (SG, 2016) `Draoda United Pigments PTE. LTD.`
- `A001542` (SG, ) `Summit  Overseas Pharmaceuticals Pte Ltd`  |  `B026961` (SG, 1991-04-08) `summit overseas pharmaceuticals pte ltd`
- `A045545` (IN, 04/01/1966) `Faluna Allied Rubber Limited`  |  `B029655` (IN, ) `Blackwater Engineering Limited`
- `A016797` (JP, 07/06/2007) `Lorind Bros. Fisheries KK`  |  `B035547` (, ) `Lorind Brothers Fisheries Kabushiki Kaisha`
- `A014975` (NL, 1992) `Hiraind Fisheries N.V.`  |  `B005252` (, 2 Jun 1992) `Hiraind Fisheries N.V`
- `A013316` (DE, ) `draind imports agro gmbh`  |  `B009011` (DE, ) `Draind Imports Agro G.m.b.H.`
- `A008391` (, 16 Jul 1954) `Yashan Forgings GmbH`  |  `B008097` (DE, 16 Jul 1954) `Yashan Forgings gmbh`
- `A045162` (GB, ) `Yashoda Finance LTD`  |  `B044106` (GB, 02/11/1964) `Yashoda Finance Ltd`
- `A006471` (AE, ) `Yorura  Overseas Infrastructure LLC`  |  `B041584` (AE, ) `YORURA OVERSEAS INFRA LLC`
- `A041275` (US, 20 Aug 1984) `Draind and Co Packaging Corporation`  |  `B010400` (US, ) `Draind and Co Packaging Corporation`
- `A045487` (BR, ) `ERIYER NATIONAL FORGINGS LTDA`  |  `B049700` (BR, 1962-01-12) `Eriyer National Forgings Ltda`
- `A032651` (AE, ) `Orvyer and Co Shipping FZE`  |  `B048261` (AE, ) `orvyer & co shipping fze`
- `A005677` (DE, 25/09/1965) `Kritiavi Alloys Aktiengesellschaft`  |  `B031006` (DE, 25 Sep 1965) `Kritiavi Alloys Aktiengesellschaft`
- `A035605` (AE, 21/08/2007) `Xanoss Brothers Forgings LLC`  |  `B039689` (AE, ) `Xanoss Brothers Forgings L.L.C.`
- `A025254` (AE, 09/17/1999) `Silverline and Co Shipping FZE`  |  `B048599` (AE, 1999-09-17) `Raveen Imports Engg. FZE`
- `A002128` (NL, 2004-11-10) `MAHENZON BROTHERS ALLOYS N.V.`  |  `B015409` (NL, 10/11/2004) `Mahenzon Brothers Alloys N.V`
- `A001900` (BR, ) `Toresh United Cables SA`  |  `B021125` (, 8 Nov 1981) `Toresh  United Cables SA`
- `A006112` (NL, 12/14/2005) `Prasika & Sons Pigments BV`  |  `B046681` (NL, 14 Dec 2005) `Prasika & Sons Pigments BV`
- `A013063` (JP, 02/13/2018) `Dhanith Brothers Castings Co Ltd`  |  `B027332` (JP, 13/02/2018) `Dhanith Brothers Castings Co. Ltd`
- `A014022` (AE, ) `Loresh Brothers Industries F.Z.E.`  |  `B017393` (AE, 1988) `Loresh Brothers Inds. FZE`
- `A029934` (IN, 21/01/2003) `Faloss Timber Private Limited`  |  `B025504` (IN, 21 Jan 2003) `Faloss Timber Private Limited`
- `A036327` (JP, 2012-08-28) `Yarrow Group Ceramics Co Ltd`  |  `B008663` (JP, 2012-08-28) `YARROW GROUP CERAMICS CO LTD`
- `A001583` (NL, 14 Jun 1979) `Noravi and Co Cement N.V.`  |  `B029428` (NL, 1979-06-14) `noravi & co cement nv`
- `A033511` (AE, 04/12/2004) `Quinzon Brothers Electronics LLC`  |  `B014445` (AE, 04/12/2004) `Quinzon Brothers Electronics LLC`
- `A012025` (FR, 1994) `Falell Fasteners SARL`  |  `B030633` (FR, 02/17/1994) `FALELL FASTENERS SARL`
- `A043519` (DE, ) `Yashard & Sons Forgings AG`  |  `B025297` (DE, 1959) `yashard and sons forgings ag`
- `A039123` (IN, 1957) `yorika ceramics private limited`  |  `B008349` (IN, ) `Yorika Ceramics Pvt. Ltd.`
- `A042383` (GB, 10 Sep 2003) `Varust Resins Limited`  |  `B027833` (GB, ) `Varust Resins Ltd`
- `A025120` (JP, ) `Xanzon Metals KK`  |  `B007508` (JP, 16 Feb 1995) `Harbour Imports Agro K.K.`

## 7. 30 pairs sharing exact lowercased name NOT in key (sampled A rows)
- Found 3955 exact-lowercased-name non-matching pairs for sampled A rows.
- `A004126` (FR, Lyon, 1986) `Gautesh and Sons Foods FZE` | `B040587` (AE, , ) `Gautesh and Sons Foods Fze`
- `A005815` (AE, Abu Dhabi, ) `Xanzon and Sons Paper Pte. Ltd.` | `B030936` (SG, Singapore, 2016) `Xanzon and Sons Paper Pte. Ltd.`
- `A006213` (GB, , 1972-10-17) `` | `B000265` (US, Dallas, 2 Aug 1996) ``
- `A006213` (GB, , 1972-10-17) `` | `B000390` (GB, Sheffield, ) ``
- `A006213` (GB, , 1972-10-17) `` | `B000494` (GB, London, ) ``
- `A006213` (GB, , 1972-10-17) `` | `B000681` (NL, Amsterdam, ) ``
- `A006213` (GB, , 1972-10-17) `` | `B000736` (NL, , ) ``
- `A006213` (GB, , 1972-10-17) `` | `B000847` (DE, HAM, ) ``
- `A006213` (GB, , 1972-10-17) `` | `B000896` (AE, ABU, ) ``
- `A006213` (GB, , 1972-10-17) `` | `B000905` (NL, Eindhoven, 02/01/1995) ``
- `A006213` (GB, , 1972-10-17) `` | `B001260` (FR, Nantes, 07/27/1992) ``
- `A006213` (GB, , 1972-10-17) `` | `B001287` (US, , 22/03/1981) ``
- `A006213` (GB, , 1972-10-17) `` | `B001397` (SG, Singapore, 10 Jul 1963) ``
- `A006213` (GB, , 1972-10-17) `` | `B001411` (BR, RIO, 2008) ``
- `A006213` (GB, , 1972-10-17) `` | `B001673` (, , 05/01/1990) ``
- `A006213` (GB, , 1972-10-17) `` | `B001789` (, Toulouse, 27/12/1960) ``
- `A006213` (GB, , 1972-10-17) `` | `B001827` (AE, Abu Dhabi, 1994) ``
- `A006213` (GB, , 1972-10-17) `` | `B001836` (BR, Sao Paulo, 1962) ``
- `A006213` (GB, , 1972-10-17) `` | `B001980` (JP, Tokyo, 14/08/2018) ``
- `A006213` (GB, , 1972-10-17) `` | `B002320` (BR, SAO, ) ``
- `A006213` (GB, , 1972-10-17) `` | `B002414` (GB, Edinburgh, 1955) ``
- `A006213` (GB, , 1972-10-17) `` | `B002504` (GB, Leeds, 01/14/2022) ``
- `A006213` (GB, , 1972-10-17) `` | `B002931` (DE, Munchen, 2007-01-26) ``
- `A006213` (GB, , 1972-10-17) `` | `B003026` (BR, Sao Paulo, 5 Sep 1955) ``
- `A006213` (GB, , 1972-10-17) `` | `B003512` (FR, , 2021) ``
- `A006213` (GB, , 1972-10-17) `` | `B003558` (DE, , 1977-04-21) ``
- `A006213` (GB, , 1972-10-17) `` | `B003682` (DE, Stuttgart, 20/06/2013) ``
- `A006213` (GB, , 1972-10-17) `` | `B003707` (AE, Dubai, ) ``
- `A006213` (GB, , 1972-10-17) `` | `B003767` (, Dubai, 1975-03-11) ``
- `A006213` (GB, , 1972-10-17) `` | `B003801` (IN, , ) ``

## 8. Sample representativeness vs all of A
| Metric | All A | Sampled A |
|---|---:|---:|
| Missing `jurisdiction` % | 8.29% | 8.28% |
| Missing `city` % | 22.23% | 21.44% |
| Missing `address_line` % | 54.78% | 55.16% |
| Missing `incorporated` % | 37.80% | 38.12% |
| Missing `registry_ref` % | 71.87% | 72.20% |
| Mean name length | 27.36 | 27.42 |

Top jurisdiction shares (All A vs Sampled A):
- `JP`: All=9.58%, Sample=9.52%
- `DE`: All=9.36%, Sample=9.04%
- `AE`: All=9.33%, Sample=9.84%
- `SG`: All=9.22%, Sample=10.60%
- `BR`: All=9.15%, Sample=8.76%
- `GB`: All=9.09%, Sample=8.12%
- `US`: All=9.07%, Sample=9.68%
- `NL`: All=9.01%, Sample=8.84%

## 9. `registry_ref` analysis on known matches
- Known positive pairs with both `registry_ref` present: 142/1649
- Exact equal: 0, same after 1st char: 142, same first 4 chars: 0
- Examples: [('A93837106', 'B93837106'), ('A21373541', 'B21373541'), ('A28842454', 'B28842454'), ('A31655446', 'B31655446'), ('A13927516', 'B13927516'), ('A88648104', 'B88648104'), ('A16458373', 'B16458373'), ('A89999411', 'B89999411'), ('A59417470', 'B59417470'), ('A87780082', 'B87780082')]