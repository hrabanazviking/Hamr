# Astrally の衣装制作と参照照合

[Astrally の統括スキル](../.agents/skills/astrally-cg-production/SKILL.md) から [衣装制作の12工程](../.agents/skills/astrally-reference-costume/SKILL.md) に進む。Astra が画像を読み、実際に編集できる形状・材質・動きを作る。CLI は部位ごとの作業順と検査を担当する。顔と衣装の混在依頼ではポートレートの工程を残し、同じ身体・姿勢で衣装を確認する。

優先順は依頼者の指定、確定した観測、承認済みの構成、未観測部の仮説。競合する資料を勝手に平均せず、どの資料をどの部分に採用したか記録する。外部の生成モデル、常駐サービスや追加プラグインは不要。リポジトリ内のスキルを直接参照できる。ホストの自動検出が有効になる時期はホストによる。

## 新しい資料で始める

1. 依頼ごとの新規フォルダを用意し、原画を変更せず保管する。出典・権利・未観測面を記す。部位ごとに固定 ID、左右、枚数、可動方式、シルエット、隠れ方、素材の境目を決める。実例は [brief.json](../examples/costume/brief.json) と隣の 4 枚の PNG。例は配線試験専用。実際の依頼には資料・マスク・許容差を改めて決める。
2. [仕様](../.agents/skills/astrally-reference-costume/schemas/costume-manifest.schema.json) に従って UTF-8 JSON を作る。版は `astrally.costume/1`。画像やマスクは仕様と同じフォルダ以下の相対パス。各 SHA-256 は `shasum -a 256 file.png` で取得する。重複キー、余分な命令、未知の分類、根拠のない特徴点は入力エラーになる。独自の型や単位は暗黙に変換しない。
3. `fit` は調整用、`holdout` は選定後の検査専用、`diagnostic` は補助観察用。補助ビューにも指定した許容差を適用する。同一バイトの画像やマスクの調整・検査への使い回しは禁止。画角変更だけで独立資料が得られたとは扱わない。独立資料がなくても制作と検査を継続し、公開可否を保留する。
4. 正面の姿勢を `poses` の先頭に置き、肘や足首の屈曲、ねじれ、装飾の最大移動などのフレームを追加する。昇順で 2〜128 点。各ビューのフレームを含める。1 Blender 単位は 1 m。着用者の左は +X、中央面は `midline_x_m`、上は +Z。左右は初期姿勢の各オブジェクトの軸平行境界箱中心で確認する。bilateral はグループ全体が両側に及ぶこと、center は宣言のみ。厳密な左右関係には別々の ID と特徴点を割り当てる。
5. カメラはシーン内の実名、ワールド位置 m、XYZ 回転度、シフト、水平センサー合わせを固定。正投影の `width_m` は既知長 m × 画像幅 px ÷ 対応長 px。透視なら `projection: perspective`、`sensor_mm` と `focal_mm` を指定する。独立な基準点で再投影を検査し、残差と仮定を `calibration` に残す。1 枚の絵から焦点距離や背面を一意には決定できない。
6. 画像ごとに同寸の単チャンネル 8 bit PNG を用意する。最前面の部位が画素を所有する。0 は背景、1〜254 は部位、255 は不明領域。縦横 16〜4096 px、正方画素、左上原点で右に x、下に y。重要な部位は専用カメラに対応する 1024〜2048 px の拡大資料も登録する。小画像の単なる拡大で細部の根拠を増やさない。
7. 全ビューで各部位の `observations` を埋める。observed には見える画素、各特徴点には所有メッシュ名、評価後の頂点番号、画像上の対応点を指定。hidden は見えてはいけない部分、inferred は推定。後者の局所誤差は採点しない。未確定領域を全体マスク照合からも除く場合は 255 で明示する。交差点は手前のラベル上の整数画素を記録する。両方に当たる画素中央のレイで奥行き順を検査する。

## CLI と復元手順

インストール済み `astrally` または互換名 `hamr` を使う。下記は新規案件フォルダ内での例。仕様のハッシュとレシートを、検査フォルダを置換しても失われない場所にも控える。

```sh
astrally costume validate brief.json > inputs.json
pin=$(python3 -c 'import json; print(json.load(open("inputs.json"))["pin"])')
astrally costume plan brief.json > plan.json
# Astra が選択された製作手順に沿って design.blend を作成し保存する
astrally costume capture brief.json --scene design.blend --out r01 --pin "$pin" --stage fit > fit.json
# 修正時は別名でシーンを保存して別の出力先で再試行する
astrally costume capture brief.json --scene design.blend --out r02 --pin "$pin" --stage audit > audit.json
receipt=$(python3 -c 'import json; print(json.load(open("audit.json"))["receipt"])')
astrally costume verify brief.json --scene design.blend --out r02 --pin "$pin" --receipt "$receipt"
```

`plan.json` は工程、前提工程、対象 ID、読むべきカード、保留ビュー、未観測部を返す。[分類と対応表](../src/hamr/costume/route.py) の種類以外は拒否される。各工程の出力は編集用シーンと変更理由。繰り返し失敗したら同一箇所の断面、別角度、単独表示で原因を切り分ける。検査資料を見た後に調整する場合は、旧判定を保管し、独立性を再設定した新規仕様で開始する。ハッシュによる同一性検査では閲覧履歴や調整履歴まで保証できない。

## 編集用 Blender シーン

保存シーンをローカルに完結させ、外部リンクをローカル化し画像をパックする。スクリプト自動実行は禁止。検査用シーンには実際の衣装と身体または宣言した身体代理を残す。検査対象外の小道具や作業用曲線はレンダーから除外する。生成インスタンスは実体化する。部位は一意のメッシュ名のリストで所有し、`count` と一致させる。物体に `obj["astrally_id"]` を指定し、評価面すべてで宣言したマテリアルを使う。仕上げは材質の `finish`、必要に応じて `repeat_mm`。UV は既定で両軸に広がりが必要。模様の実ピッチ、織り目の方向、光沢、透過の芸術的適否は別途観察する。ID パスは不透明な面を前提とする。

身体は layer 0。衣装や装飾は正の番号で、手前に置くものを大きくする。前後関係が場所で逆転する編み込みは区間ごとに分ける。可動部は `binding` を soft 又は rigid とし、全オブジェクトに追従先、必要なら骨名、頂点とソケット空間での基準点 `offset_m` を付ける。プレートと留め金には rigid を使う。fixed はワールド静止の部位専用。

[craft.py](../src/hamr/costume/craft.py) は Blender Python 内で利用する。実際の作例コードは [tools/costume_fixture.py](../tools/costume_fixture.py) にある。自分で管理するコードからのみ呼び、仕様内の文字列を実行しない。

```python
import runpy
from pathlib import Path
craft = runpy.run_path(str(Path("src/hamr/costume/craft.py").resolve()))
mat = craft["material"]("Trim", "leather", (0.16, 0.07, 0.03), repeat_mm=18)
edge = craft["mesh"]("Tab", "strap_end",
    [(0,0,0), (.028,0,0), (.028,0,.06), (0,0,.06)], [(0,1,2,3)], mat)
craft["layer"](edge, thickness_mm=3, bevel_mm=0.7)
```

- `panel` は反時計回りの輪郭を mm から編集可能な 1 対 1 のベジェ曲線に変換する。各辺は start から次の start まで。handles は 0〜2 点。grain と allowance_mm は属性として保存する。裁断線の作成、縫製、ドレープは制作担当が行う。
- `sewn` とした辺は必ず1回ずつ対にし、orientation は opposed。縫い代を除く縫合長を曲線上 128 分割で近似し、長辺 ÷ 短辺 ≤ 1 + ease を確認する。両端の vertices は各型紙の進行方向でメッシュ上の連続した辺を記す。評価時は B を逆転し各 65 点で最大隙間を計測する。省略された縫い目自体の有無は資料から別途判断する。
- `folds` は頂点ごとの圧縮量から張力を差し引き、法線方向に変位する編集用シェイプキーを作る。縫合線と固定部は振幅をゼロにする。`layer` は厚みとベベル、`sweep` は断面の変化する帯・靴・指などの下地。指の分岐、靴底、開口部を手で整える。
- `mount` は世界位置を維持して親子付けし、`repeats` は個別の名前、変換、ソケットで独立複製する。未使用の原型は検査用シーンから外す。素材の切り替えや重要な模様には専用の部位 ID を使う。

## 判定・再検査・引き渡し

`capture` は新規の拡張子なし出力先を要求する。保存シーンを Blender で開き直し、自動実行を無効にし、Cycles CPU 2 スレッド、確認用 4 サンプル、ID 用 Raw 1 サンプルで描画する。制限は 1 回 360 秒。fit は検査専用画像を描画・採点しないが、入力ファイルの整合性と全指定姿勢は調べる。audit では全ビューを調べる。モーションブラーや合成効果を除いた診断用画像なので、最終カットの画作りも別途確認する。

| 独立した検査 | 判定内容 |
| --- | --- |
| 可視領域 | 身体を除く全体 IoU の初期下限は 0.97、各部位は 0.95。マスクが隠す内部は対象外 |
| 寸法 | 参照・評価の各可視境界箱の幅と高さについて比の 1 からの偏差の大きい方。既定上限 0.01 |
| 特徴点・輪郭 | 対応頂点の投影距離と、穴を含む内側輪郭の双方向平均最近傍距離を別々に参照部位の境界箱長辺で割る。既定上限は順に 0.01、0.02 |
| 数・左右・順序 | オブジェクト数、所有者、初期左右、画素ごとの交差順を別に確認。全体が一致しても相殺しない |
| 接続・変形 | サンプル各フレームのソケット誤差、剛体の局所座標変化、伸び、潰れ、トポロジー、縫い合わせ、消失を確認。少なくとも一つの衣装メッシュに動きが必要 |
| 干渉 | 別メッシュ間で身体対衣装、衣装対衣装を区別。BVH の交差、閉じた面での内包、頂点対面の最短隙間を検査。既定隙間 0.25 mm |

値は案件ごとに**制作前**に決める。ここでの数値は受入条件。192 px の試験図では離散化に合わせて一部の閾値を明示的に変えている。小さなモチーフの精度を全身の画素数で正規化しない。意図的接触の自動除外、自己衝突、辺対辺の厳密な最短距離、連続時間の衝突保証はない。必要に応じて状態を代表する中間フレームを加える。薄布や接触箇所は別断面で確認し、計測用代理を使用した箇所を申告する。

`request.json` に解決済み仕様、`samples.json` に評価値、[report.json](../.agents/skills/astrally-reference-costume/schemas/validation-report.schema.json) に判定と部位別の修正経路が入る。`ビュー名.部位名.png` は資料、確認用描画、差分の順。異なる ID の重なりは紫、欠損は赤、余分な領域は青緑で示す。追加の材質・装飾表現は原寸と上映サイズの両方で確認する。

`verify` は外側の `.pin` と保存したレシートを使い、仕様・参照・シーン・衣装コード・輪郭コード・検査ファイルの整合性を調べ、数値判定と画像差分を再計算する。Blender は再実行しない。再描画には新しい出力先で capture する。署名や第三者認証は行わない。終了コード 2 は入力・実行・整合性の失敗、1 は修正または審査の拒否、0 でも `release` が false なら未承認。`limited` は独立ビュー、観測、衣装の特徴点の不足などを示す。

`awaiting_independent_review` のときは独立の担当者に実物、全ビュー、全指定姿勢、未観測部の説明を渡す。実際に確認した担当者が [review.json](../.agents/skills/astrally-reference-costume/schemas/review.schema.json) の reviewer、evidence（レシート）、views、frames、parts、art、motion に記録する。部品、見た目、動きについて各 result に accept または revise、observation に具体的な所見を入れる。全件の承認がある場合だけ release が真になる。制作担当自身が別名で承認してはいけない。

```sh
astrally costume verify brief.json --scene design.blend --out r02 --pin "$pin" --receipt "$receipt" --review review.json
```

## ローカルで再現する

リポジトリのルートから既存の Python 環境と PATH 上の Blender を使う。未使用の作業名を選び、生成した vest または belt に移動して上の手順で確認する。合成図の調整用と検査用の違いは 50 mm の平行移動であり、独立した人物資料の代用にはできない。

```sh
.venv/bin/python tools/costume_fixture.py output/test-costume-01
RUN_BLENDER=1 ASTRALLY_CLI="$HOME/.local/bin/astrally" .venv/bin/python -m pytest -q tests/test_costume.py
astrally costume schema brief
astrally costume schema report
astrally costume schema review
```

## 手法の出典と適用範囲

依頼者の調査資料の区分に合わせて Astrally 用に独自実装した。外部コード、スキル本文、画像、モデル、インストーラは同梱していない。外部プロジェクトを追加依存にもしていない。

| 参照先 | Astrally で担当する範囲 |
| --- | --- |
| [RobLe3/cc-blender-skill](https://github.com/RobLe3/cc-blender-skill) | 資料固定、対応点、工程別の再比較 |
| [EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills) と [Blender Studio](https://studio.blender.org/training/stylized-character-workflow/) | 型紙、重ね着、限られた張力・圧縮領域での造形、装飾の個別編集 |
| [colinurbs/claude-modeling-skills](https://github.com/colinurbs/claude-modeling-skills) | 寸法・輪郭・方向の検査 |
| [majidmanzarpour/blender-game-skills](https://github.com/majidmanzarpour/blender-game-skills) | 画像比較と独立審査。納品形式への変換・再インポートは本経路の範囲外 |
| [JCaraballo113/agent-skills](https://github.com/JCaraballo113/agent-skills) | 仕様、実行記録、保存シーンからの再現 |
| [PatternGSL](https://lagrangeli.github.io/PatternGSL/)、[Dress-1-to-3](https://dress-1-to-3.github.io/)、[SewFormer](https://sewformer.github.io/)、GarmentCode、[FashionCraft](https://github.com/opopina/fashioncraft) | パネル、縫合対応、編集可能な記述の考え方。学習済み推定器、画像からの自動型紙復元、物理最適化を導入していない |

参照の領域分け、特徴点の選定、姿勢合わせ、背面仮説、手直し、クロスシミュレーションや最終画質判断は制作作業として残る。画像から自動で見えない面を確定する機能はない。

## 開口・厚み・重なりを照合する追加工程

[独立した襟・身頃・分離袖の仕様例](../examples/costume-structure/brief.json) と [構造カード](../.agents/skills/astrally-reference-costume/references/costume-structure.md) を参照する。該当する任意の部位で `construction` またはカメラの `sections` を宣言すると、12工程のうち材質の工程に入る前に `structure` が追加される。作業前から検査要件に含め、最初の形状試作で一度 fit を実行する。無彩色の `*-clay.png` を確認してから材質や刺繍を仕上げる。CLI は製作順を案内する。Blender 上での担当者の編集順や、視認による承認までは自動化しない。

- **部品の独立性**　個別の ID・オブジェクトを与え、身頃と袖を同じ形状に統合しない。`construction` はモディファイア適用後の各オブジェクトについて components（連結成分数）、boundaries（境界の輪の数）、genus（貫通する穴の総数）、rationale（観測根拠または仮説）を持つ。開いた一枚布なら通常 1・1・0、筒状の厚みのない袖は 1・2・0、筒の内側を残した厚い袖は 1・0・1。方向が揃った多様体が前提。複雑な非多様体や自己交差に対して位相を完全には保証しない。
- **断面の観測**　ビューの `sections` に id、ピクセル座標 x・y、最前面の owner、そこを通らない部品のリスト absent、下に存在する under、表面間の最小距離 min_relief_mm、閉じた部品の最小通過長 min_thickness_mm を必要に応じて記す。開口の例は `{"id":"open_l","x":310,"y":112,"owner":"proxy","absent":["sleeve_l","foundation","facing"]}`。背景のみの空白はこの版ではマスクで照合する。交差のある開口は見える下地を owner にする。
- **限界**　通過長はその物体の最初と次の交点の距離であり、板の法線厚とは斜めから見た場合に異なる。平行に近い入射や別の折り返しへの命中を避け、正対する複数の点と断面・斜視を併用する。単眼資料に奥行きがない場合、数値は仮説と明記する。裏側や指定点の間を自動保証しない。
- **形状作成**　`craft["loft"](name, owner, rows, mat, wrap=False)` で、同一頂点数の複数の 3D 弧を四角面で結び、各辺長に対応する UV を作る。rows は m 単位。左右別の肩線、折り返し、裾の高低を与える。wrap=True では始点を重複させず、両端に蓋をしない。内側の空間を残すため厚みは layer で別に調整する。構造例は `.venv/bin/python tools/costume_structure_fixture.py output/test-structure-01` で再生成できる。

この工程の異常判定は画像上の形状比率とは独立している。例えば全く同じ正面 ID でも、厚みが 5 mm から 0.2 mm に縮んだ変更や、二層の前面距離が 28 mm から 9 mm に縮んだ変更を退けられる。

## 露出した肩とデザインされた袖の区別

各ビューの任意項目 `shoulder_arcs` に下記のような観測値を置く。既存の指定なしの案件は対象外。左右を別の id で登録し、同じ長さや高さを強制しない。左上原点で画像の上側から観測できる輪郭を使い、鎖骨側から腕側へ、等間隔の x で5〜128点を採る。下降順の x も使用できる。数値は例で、対象画像ごとに読み取る。

```json
{
  "id": "near",
  "owner": "torso",
  "profile": "exposed",
  "xy": [[120, 84], [116, 85], [112, 87], [108, 89], [104, 92]],
  "band_px": 10,
  "tolerance_px": 2.0,
  "bend_tolerance_px": 2.0
}
```

- `exposed` は映っている身体、`puff` と `angular` は衣装や装飾のIDを指定する。見えていない肩の推定輪郭は入力しない。意図した膨らみや角も元資料どおりに評価する。未観測・重複・画像外の指定は検証で拒否する。粗いラベルと手描きの点を併用する場合、同じ列で上下3画素以内に所有者のラベルが必要。
- `plan` は該当部位を形状検査へ追加する。`capture` は固定カメラのIDレンダーから各点の上下 band_px 内で最初に見える所有者を測る。帯の上端にかかった輪郭や全く見えない点は `shoulder_visibility` で止める。参照 y から実測 y を引いた値が正なら盛り上がり。絶対差の最大値が許容値を超えると `shoulder_outline` を記録する。
- 輪郭の曲がりは、各点から左右1点、2点離れた端点を結んだ弦と中央の点の縦距離を使う。符号付き距離の参照との差の最大値が許容値を超えると `shoulder_bend` を記録する。3次元曲率や角度を推定する指標ではない。画素精度に見合う許容差を設定する。
- Blender の `craft["shoulder_bridge"](name, owner, mat, center, negative, positive, sockets, ring_size=32)` は胸中央から左右に続く単一の四角面メッシュを作る。各断面は `(上端または外側のxyz, 下端または内側のxyz, 前後半径, 腕への追従率)`。レスト時のワールド座標、単位m、奥行きY。中央の追従率は0。左右の断面列は胸側から遠位へ各3〜256個を与え、追従率を増やす。上側と脇側を変える場合は `(上側の率, 脇側の率)` とする。左右の sockets は上腕の動きに合わせた2オブジェクトで、固定側は None。肩内側のキャップを重ねず、両端は開放する。胴体の接続、親子関係と実際の衣装の位置合わせは作者が行う。
- `verify` は実装のハッシュも検証する。更新前に収録した証跡はその版で保管し、現行実装での比較は変更前後のシーンを別の出力先で再度収録する。全体の接触・変形判定と目視の判断は別に残す。
