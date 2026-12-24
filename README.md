<p align="center">
  <img src="images/addon.jpg" alt="polytopes width="100%">
</p>

# Info ⚠️
Please excuse me regarding the correct mathematical terms; I am unfortunately not a mathematician, so they are sometimes certainly not correct. The Addon has a german language menu, please see the translation below to understand.

# Swirlhedra

A Blender extension that builds S-plate sculptures in the spirit of George Hart's *Frabjous*. You shape one plate, and the add-on places all copies by polyhedral symmetry. It gives them thickness with clean mitred joints and can merge everything into one solid that is ready for 3D printing.

- **Blender:** 4.2 or newer (tested on 4.5 LTS and 5.3)
- **Panel:** 3D Viewport › Sidebar (`N`) › **Swirlhedra** tab
- **UI language:** EN / DE toggle in the panel header
- **License:** GPL-3.0-or-later

## Install

- From Blender: *Edit › Preferences › Get Extensions*, search for **Swirlhedra** and click **Install**.
- From a file: download `swirlhedra-1.0.0.zip`, then *Edit › Preferences › Get Extensions* › top-right menu › **Install from Disk…**

In the Swirlhedra tab, click **Create star**. This adds the object `Swirlhedra` to the active collection.

## Screen Shot (click to visit)

Beside the Blender Addon Version you´ll find a a *.HTML version if you are not a Blender User

[![watch](images/screen.jpg)](https://smice-art.github.io/Rhombic-Studio/)

## How it works

Each plate is cut from a rhombus whose long diagonal is 2. The cut is an S-curve with **180° point symmetry**. Plates sit on the **2-fold axes** of a rotation group, at distance **D** from the centre. Because every plate is 180°-symmetric, the number of plates is the number of rotations ÷ 2.

Plates are never welded. Wherever plates touch, the thickness is cut on a mitre:

- **2 plates** share each straight tip segment.
- **3 or more plates** meet at each tip.

## Controls

| Section | Control | What it does |
|---|---|---|
| Presets | **Load preset…** | Lists your saved presets with their base form; click one to load it. |
| | Name + **Save** / **Delete** | Saves all settings under the name, or deletes that preset. Presets are JSON files in the extension's user folder and work in every .blend file. |
| | **Import / Export** | Exchange presets as `.json` files – the same format the HTML studio uses. |
| Outline | **Straight tip** (`s`) | Length of the straight segment at each tip. This sets point **T** on the rhombus edge. |
| | **Edge handle E** (`e`) | Bézier handle **E**. It slides along the rhombus edge. |
| | **W, C, F · x/y** | Free control points: inflection **W**, handle **C**, end handle **F**. They scale with the rhombus width. |
| | **Curve resolution** | Number of curve segments, from 4 to 200. |
| Base | **Base** (dropdown) | **Cube · 6** (square, α = 90°), **Rhombic dodecahedron · 12** (α = 70.53°), **Triacontahedron · 30** (golden rhombus, α = 63.43°, the original), **Medial triacontahedron · 30** (slim rhombus, α = 41.81°, turned 90°; all star tips meet five-fold) and **Five cubes · 30** (30 squares forming the compound of five interlocked cubes). |
| | **Plane distance D** + presets | Named presets, ordered from small to large D: **Star**, **Compound** or **Closed** (the plates meet and close the form), **Pierced** (plates pass through each other, no joints) and **Exploded** (plates float apart). The line below shows which state the current D gives; hover a button for details. |
| | Joint info | How many points are shared by 2 or more plates, i.e. whether the plates still touch. |
| Thickness | **Thickness**, **inward / both sides / outward** | Plate thickness and the side it grows to. |
| | **Mitre run-out** | Blends the mitre offset at **T** smoothly into the curve, as a multiple of the offset. 0 gives a hard step; 8–12 looks clean. |
| | **Scale** | Overall scale. The rhombus is 2 × scale tall. |
| | **Auto Smooth** + angle | Smooth shading, with edges above the angle kept sharp. |
| | **Colour** | **Groups** (mutually orthogonal plates), **Single**, or **Outer / Edge / Inner**. The layer colours are editable. |
| Bevel | **Bevel edges** | Adds a Bevel modifier (`Swirl_Bevel`, angle limit 30°) that rounds the plate edges. Use this instead of Subdivision Surface. |
| | **Width / Segments** | Bevel width and number of segments. |
| Output | **Create print version** | Makes a copy (`…_print`) with all plates merged by an exact boolean into one closed, manifold mesh. With Bevel edges on, the merged solid is bevelled afterwards, so the joints stay closed. |

A warning appears if the outline crosses itself.

## Images
| Object | Preview |
| :--- | :--- |
| <img src="images/3.jpg" width="250"> | <img src="images/2.jpg" width="250"> |
| <img src="images/3.jpg" width="250"> | <img src="images/2.jpg" width="250"> |
| <img src="images/3.jpg" width="250"> | <img src="images/2.jpg" width="250"> |

## Typical workflow

1. Choose the base and D, then shape the outline. Thickness 0 previews faster.
2. Set the thickness, the direction and the mitre run-out.
3. Click **Create print version**, then use *File › Export › STL* (selection only).

## Tips

- Everything is regenerated from the parameters. Don't edit the `Swirlhedra` object by hand, because the next change overwrites it.
- **No Subdivision Surface.** Each plate face is one large n-gon, and OpenSubdiv can crash Blender on it. The add-on switches off any Subdivision modifier on the generated object automatically and shows a warning; use **Bevel edges** instead.
- With Bevel edges on, the print version takes more time and memory, especially at high curve resolution.
- For rendering, use the generated object. Use the merged print version only for printing.
- The companion **HTML studio** (`Swirlhedra.html`, one file, runs in any browser) is the same tool for people without Blender: all five base forms, plane distance D with the named presets, outline editor, mitred thickness with run-out, presets (stored in the browser, exchanged as the same JSON files), EN/DE, STL (whole object, single part, flat part or all parts as ZIP) and SVG of the outline for laser cutting. Its geometry matches the add-on vertex for vertex. Bevel, Auto Smooth and the merged print version are Blender-only.
- **Open preset folder** (in the preset menu) shows where your presets are, e.g. to back them up or share them.

## Credits

Inspired by the S-plate sculptures of George W. Hart. Made by smice.art – source and issues: https://github.com/smice-art/Rhombic-Studio
## Blue Print

![PREVIEW](images/blue.jpeg)

## Release Notes

### v1.0.0 (December 22, 2026)
- **Publishing**: First public upload of the Add-on.

### Blender
![Blender](https://img.shields.io/badge/Blender-4.58-greenorange)
![Blender](https://img.shields.io/badge/Blender-5.0-orange)
