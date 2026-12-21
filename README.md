<p align="center">
  <img src="images/addon.jpg" alt="polytopes width="100%">
</p>

# Info ⚠️
Please excuse me regarding the correct mathematical terms; I am unfortunately not a mathematician, so they are sometimes certainly not correct. The Addon has a german language menu, please see the translation below to understand.

# Rhomb Studio

A small Blender add-on that builds a **Great Rhombic Triacontahedron** from 30 identical S-shaped plates. You shape a single plate, and the add-on places all 30 copies, gives them thickness with clean mitred joints, and can merge them into one solid that is ready for 3D printing.

- **Blender:** 4.2 or newer (tested on 4.5 LTS and 5.3)
- **File:** `rtk_studio.py` (one file)
- **Panel:** 3D Viewport › Sidebar (`N`) › **RTK** tab

## Install

1. *Edit › Preferences › Add-ons* › top-right menu › **Install from Disk…**
2. Choose `rtk_studio.py` and enable **Rhomb Studio**.
3. In the RTK tab, click **Stern erzeugen** (Create star). This adds the object `RTK_Stern` to a new collection, `Rhombentriakontaeder`.

## Screen Shot (click to visit)

Beside the Blender Addon Version you´ll find a a *.HTML version if you are not a Blender User

[![watch](images/screen.jpg)](https://smice-art.github.io/Rhombic-Studio/)

## How it works

Each plate is cut from a golden rhombus. Its long diagonal is 2 and its short diagonal is 2/φ. The cut is an S-curve with **180° point symmetry**. The plate sits at distance **1/φ²** from the centre, and the 60 rotations of the icosahedral group place it in **30 orientations**.

Plates never get welded. Wherever plates touch, the thickness is cut on a mitre:

- **2 plates** share each straight tip segment (60 joints).
- **3 plates** meet at each tip (20 vertices).

## Controls

| Section | Control | What it does |
|---|---|---|
| Kontur (outline) | **Spitze gerade** (`s`) | Length of the straight segment at each tip. This sets point **T** on the rhombus edge. |
| | **E auf Kante** (`e`) | Bézier handle **E**. It slides along the rhombus edge. |
| | **W · x/y**, **C · x/y**, **F · x/y** | Free control points of the S-curve: inflection **W**, handle **C**, end handle **F**. |
| | **Kurvenauflösung** | Number of curve segments, from 4 to 200. |
| | **Kontur zurücksetzen** | Resets the outline to its default values. |
| Dicke (thickness) | **Dicke** | Plate thickness, in model units. |
| | **Gehrung auslaufen** | Blends the mitre offset at **T** smoothly into the curve. The value is a multiple of the offset; 0 gives a hard step, and 8–12 looks clean. |
| | **innen / beiden Seiten / außen** | Grows the thickness inward, to both sides, or outward. |
| | **Maßstab** | Overall scale. The rhombus is 2 × scale tall. |
| | **Auto Smooth** + angle | Smooth shading, with edges above the angle kept sharp. It is reapplied on every change. |
| Colour | **5 Gruppen / Einfarbig / Außen-Kante-Innen** | Colour by group (5 × 6 mutually orthogonal plates), in a single colour, or by face layer (outer, edge, inner). The layer colours can be edited in the panel. |
| Output | **Druckversion erzeugen** | Makes a copy, `RTK_Stern_Druck`, with all plates merged by an exact boolean into one closed, manifold mesh. |

A warning appears if the outline crosses itself.

## Images
| Object | Preview |
| :--- | :--- |
| <img src="images/3.jpg" width="250"> | <img src="images/2.jpg" width="250"> |

## Typical workflow

1. Shape the outline with the sliders. Thickness 0 previews faster.
2. Set **Dicke**, the direction, and **Gehrung auslaufen**.
3. Click **Druckversion erzeugen**, then use *File › Export › STL* (selection only).

## Tips

- Everything is live and regenerated from the parameters. Don't edit `RTK_Stern` by hand, because the next slider change overwrites it.
- For rendering, use `RTK_Stern` directly. Use the merged print version only for printing.
- The companion **HTML studio** (`Rhombentriakontaeder-Studio3.html`) uses the same geometry, mitre and run-out. It adds a 2D profile editor plus STL/SVG export.

## Blue Print

![PREVIEW](images/blue.jpeg)

## Release Notes

### v1.0.0 (December 22, 2026)
- **Publishing**: First public upload of the Add-on.

### Blender
![Blender](https://img.shields.io/badge/Blender-4.58-greenorange)
![Blender](https://img.shields.io/badge/Blender-5.0-orange)
