---
name: hamr-face-makeup
description: Apply cosplay makeup techniques to Hamr’s procedural Blender portraits. Use for anime character eye shape, eyeliner, lashes, brows, eyeshadow, blush, highlights or lip color, including コスプレメイク and 顔メイク.
---

# Hamrのキャラクターメイク

参考画像か希望の印象から、どこに視線を集めるかを決める。正面の生え際、顎、左右の目頭と目尻、瞳の中心、口角を見比べる。横顔でもずれている顎や鼻は `src/hamr/scripts/portrait.py` の `PROFILE` と `face_y` で先に直す。顔立ちを保ちたい依頼では輪郭と眼球位置を固定する。

## 鼻と下顎を参照に合わせる

[顔の寸法と見え方の照合](../../../docs/PortraitTextiles.md#face)をメイク前後に行う。被写体、表情、カメラと光を固定し、瞳孔間距離で正規化する。鼻翼の実幅、横顔の突出、影とハイライトの広がりを別々に記録する。頬と顎の幅、口元から顎先までの高さ、左右の傾きと顎角を比較する。前髪で隠れた頬や横顔の情報がない場合は未判定とする。参照にある幅広い鼻や角張った顎も尊重する。微調整は作業コピーの `Detail.Face` で行い、肌の産毛、目、まつ毛、髪の位置を再点検する。

## コスプレの技法をメッシュに移す

- **切れ長の目**。上のラインは黒目の外から太くし、目尻をわずかに跳ねる。長さの違う睫毛を扇状に束ね、下のラインは外側に短く置く。目が離れて見えるなら外への延長を抑え、目頭側の密度を上げる。丸さを出すなら上まぶた中央の高さと下まぶたの光を増やす。[COSPLAY MODEの目の形別の実例](https://cosplaymode.net/howto/1048/)
- **二重と涙袋**。上まぶたの曲率に沿って薄い赤茶のダブルラインを入れる。目尻のくの字に暗色を重ね、下まぶたの内側には細く光を入れる。瞳の上は睫毛の影で落とし、下に虹彩色を残す。キャッチライトは左右で同じ光源方向にする。[コスプレ撮影用の重ね方](https://cosplaymode.net/howto/182/)
- **眉と頬**。眉頭を淡く、眉山から眉尻は細く抜く。頬骨に沿う斜めの楕円で血色をなじませ、目の下に小さく明るい面を残す。鼻先の小さな光で十分なら鼻筋の影を増やさない。[女性キャラクターのハイライト](https://cosplaymode.net/howto/416/)
- **口元**。上唇の山、口の合わせ目、下唇の丸みを別に調整する。中央だけ色を重ね、下唇中央の短い艶を口角より明るくする。[資生堂の立体感メイク](https://www.shiseido.co.jp/sw/beautyinfo/sp/DB009573/)

## 実装と確認

`face` で広い色面を左右共通の局所座標から NumPy で計算し、前面に限定する。`Paint` は線形 RGB の乗算値。細い線は `eye` の `patch` または `mouth` の曲面で顔に沿わせる。線を足したら対応する表情キーの変形にも含める。横顔で肌から浮いていないか、閉眼で瞳や白目が残らないか、開口で艶が宙に浮かないかを確かめる。

リポジトリ直下で修正前後を別フォルダに保存する。Tsubaki での例は次の通り。

```sh
dir=output/makeup-review/01
hamr build examples/tsubaki.yaml --base portrait -o "$dir"
blender -b "$dir/tsubaki.blend" --python-exit-code 1 -P tools/portrait_views.py -- "$dir" 1280 48 metal expressions --cycles-device METAL
```

同じ照明・解像度・サンプル数の正面、斜め、横顔、顔アップとワイヤーを実際に開いて比較する。変えた要素が通常の表示サイズでも効いているかを説明する。GLB や VRM も納品する場合は `baseColorFactor` と `COLOR_0` の両方を確認する。Blender 固有の輪郭シェーダーは他のビューアで同一に見えるとは限らない。
