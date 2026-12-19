#!/usr/bin/env python3
"""Builds gfx/FX of the Globe mod from the installed game's own shaders.

Every shader the mod ships is the vanilla file with a few lines added (the
globe warp in the vertex stage, a clip and some colour in the pixel stage), so
nothing is copied from another mod and a game patch only needs a re-run.

    python3 tools/build.py             # EU4_GAME may point at the install
    python3 tools/build.py --check     # fail if gfx/FX is out of date

The library is tools/globe_lib.txt (-> gfx/FX/globe.fxh), the sky and polar
caps tools/globe_sky.txt (-> gfx/FX/globe_sky.fxh).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
OUT = os.path.join(MOD, "gfx", "FX")
GAME = os.environ.get(
    "EU4_GAME", "/mnt/data/SteamLibrary/steamapps/common/Europa Universalis IV")
SRC = os.path.join(GAME, "gfx", "FX")


def rep(text, old, new, count=1):
    found = text.count(old)
    if found != count:
        raise SystemExit(f"expected {count}x, found {found}x:\n{old}")
    return text.replace(old, new)


def add_include(text, *names):
    line = '\t"standardfuncsgfx.fxh"\n'
    extra = "".join(f'\t"{n}"\n' for n in names)
    return rep(text, line, line + extra)


# `float4 main( TYPE NAME ) : PDX_COLOR {` opens a pixel shader.
def after_main(text, signature, statement, count=1):
    head = f"\t\tfloat4 main( {signature} ) : PDX_COLOR\n\t\t{{\n"
    return rep(text, head, head + f"\t\t\t{statement}\n", count)


def pdxmap(t):
    t = add_include(t, "globe.fxh")
    t = rep(t, "VertexOut.position = mul( ViewProjectionMatrix, float4( VertexOut.prepos, 1.0f ) );",
            "VertexOut.position = mul( ViewProjectionMatrix, float4( GlobeWarp( VertexOut.prepos ), 1.0f ) );", 2)
    # sea floor
    t = rep(t, "\t\t\tclip( WATER_HEIGHT - Input.prepos.y + TERRAIN_WATER_CLIP_HEIGHT );\n",
            "\t\t\tclip( GlobeVisible( Input.prepos ) );\n"
            "\t\t\tclip( WATER_HEIGHT - Input.prepos.y + TERRAIN_WATER_CLIP_HEIGHT );\n")
    t = rep(t, "\t\t\treturn float4( vOut, 1.0f );\n\t\t}\n\t]]\n\n\tMainCode PixelShaderTerrain\n",
            "\t\t\treturn float4( GlobeShade( vOut, Input.prepos ), 1.0f );\n\t\t}\n\t]]\n\n\tMainCode PixelShaderTerrain\n")
    # land
    t = rep(t, "\t\t{\n\t\t#ifndef MAP_IGNORE_CLIP_HEIGHT\n",
            "\t\t{\n\t\t\tclip( GlobeVisible( Input.prepos ) );\n\t\t#ifndef MAP_IGNORE_CLIP_HEIGHT\n")
    t = rep(t, "\t\t\t\treturn float4( vTIColor.rgb, 1.0f );\n",
            "\t\t\t\treturn float4( GlobeShade( vTIColor.rgb, Input.prepos ), 1.0f );\n")
    t = rep(t, "\t\t\treturn float4( lerp( ComposeSpecular( vOut, 0.0f ), vTIColor.rgb, fTI ), 1.0f );\n",
            "\t\t\tvOut = lerp( ComposeSpecular( vOut, 0.0f ), vTIColor.rgb, fTI );\n"
            "\t\t\treturn float4( GlobeShade( vOut, Input.prepos ), 1.0f );\n")
    # shadow term pass
    t = rep(t, "\tMainCode PixelShaderTerrainUnlit\n\t[[\n\t\tfloat4 main( VS_OUTPUT_TERRAIN Input ) : PDX_COLOR\n\t\t{\n",
            "\tMainCode PixelShaderTerrainUnlit\n\t[[\n\t\tfloat4 main( VS_OUTPUT_TERRAIN Input ) : PDX_COLOR\n\t\t{\n"
            "\t\t\tclip( GlobeVisible( Input.prepos ) );\n")
    return t


def pdxwater(t):
    t = add_include(t, "globe.fxh")
    t = rep(t, "VertexOut.position = mul( ViewProjectionMatrix, float4( VertexOut.pos.x, VertexOut.pos.y, VertexOut.pos.z, 1.0f ) );",
            "VertexOut.position = mul( ViewProjectionMatrix, float4( GlobeWarp( VertexOut.pos ), 1.0f ) );", 2)
    t = after_main(t, "VS_OUTPUT_WATER Input", "clip( GlobeVisible( Input.pos ) );", 3)
    t = rep(t, "\t\t\treturn float4( lerp( ComposeSpecular( outColor, specular * vFoW ), vTIColor.rgb, TI ), 1.0f - waterHeight );\n",
            "\t\t\tfloat3 vWaterOut = GlobeWater( ComposeSpecular( outColor, specular * vFoW ), Input.pos, 0.4f );\n"
            "\t\t\treturn float4( lerp( vWaterOut, vTIColor.rgb, TI ), 1.0f - waterHeight );\n", 2)
    return t


def border(t):
    t = add_include(t, "globe.fxh")
    t = rep(t, "\t\t\tVertexOut.pos = pos.xyz;\n",
            "\t\t\tVertexOut.pos = pos.xyz;\n\t\t\tpos.xyz = GlobeWarp( pos.xyz );\n")
    return after_main(t, "VS_OUTPUT_BORDER Input", "clip( GlobeVisible( Input.pos ) );", 2)


def river(t):
    t = add_include(t, "globe.fxh")
    t = rep(t, "\t\t\tOut.vPrePos_Fade.xyz = vTmpPos.xyz;\n",
            "\t\t\tOut.vPrePos_Fade.xyz = vTmpPos.xyz;\n\t\t\tvTmpPos.xyz = GlobeWarp( vTmpPos.xyz );\n")
    return after_main(t, "VS_OUTPUT In", "clip( GlobeVisible( In.vPrePos_Fade.xyz ) );")


def strait(t):
    t = add_include(t, "globe.fxh")
    t = rep(t, "\t\t\tfloat4 vPos = float4( v.vPosition.xyz, 1.0f );\n",
            "\t\t\tfloat4 vPos = float4( v.vPosition.xyz, 1.0f );\n"
            "\t\t\tfloat3 vFlatPos = vPos.xyz;\n\t\t\tvPos.xyz = GlobeWarp( vPos.xyz );\n")
    t = rep(t, "Out.vPos = vPos.rgb;", "Out.vPos = vFlatPos;")
    return after_main(t, "VS_OUTPUT v", "clip( GlobeVisible( v.vPos ) );")


def mapname(t):
    t = add_include(t, "globe.fxh")
    t = rep(t, "\t\t\tfloat4 vPos = float4( v.vPosition, 1.0f );\n",
            "\t\t\tfloat4 vPos = float4( v.vPosition, 1.0f );\n\t\t\tvPos.xyz = GlobeWarp( vPos.xyz );\n")
    t = after_main(t, "VS_OUTPUT v", "clip( GlobeVisible( v.vPrepos ) );")
    return rep(t, "\t\t\tvSample.a *= vTargetOpacity_Fade.x * vTargetOpacity_Fade.y;",
               "\t\t\tvSample.a *= vTargetOpacity_Fade.x * vTargetOpacity_Fade.y;\n"
               "\t\t\tvSample.a *= smoothstep( 0.05f, 0.3f, GlobeFacing( v.vPrepos ) );")


def traderoute(t):
    t = add_include(t, "globe.fxh")
    t = rep(t, "\t\t\tOut.vPos = vPos.xyz;\n",
            "\t\t\tOut.vPos = vPos.xyz;\n\t\t\tvPos.xyz = GlobeWarp( vPos.xyz );\n")
    return after_main(t, "VS_OUTPUT v", "clip( GlobeVisible( v.vPos ) );", 2)


def arrow(t):
    t = add_include(t, "globe.fxh")
    t = rep(t, "\t\t\tOut.vPos = pos.xyz;\n",
            "\t\t\tOut.vPos = pos.xyz;\n\t\t\tpos.xyz = GlobeWarp( pos.xyz );\n")
    return after_main(t, "VS_OUTPUT v", "clip( GlobeVisible( v.vPos ) );")


def particle(t):
    t = add_include(t, "globe.fxh")
    return rep(t, "Out.vPosition = mul( ViewProjectionMatrix, float4( v.vPosSize.xyz, 1.0 ) );",
               "Out.vPosition = mul( ViewProjectionMatrix, float4( GlobeWarp( v.vPosSize.xyz ), 1.0 ) );")


def tree(t):
    t = add_include(t, "globe.fxh")
    t = rep(t, "\t\t\tOut.vPos = Out.vPosition.xyz;\n\t\t\tOut.vPosition = mul( ViewProjectionMatrix, Out.vPosition );\n",
            "\t\t\tOut.vPos = Out.vPosition.xyz;\n"
            "\t\t\tOut.vPosition = mul( ViewProjectionMatrix, float4( GlobeWarp( Out.vPos ), 1.0f ) );\n")
    # a forest is a speck from up there: skip it once the globe is mostly closed
    return after_main(t, "VS_OUTPUT In",
                      "clip( GlobeVisible( In.vPos ) );\n\t\t\tclip( 0.4f - GlobeBlend() );", 2)


def pdxmesh(t):
    t = add_include(t, "globe.fxh")
    t = rep(t, "\t\t\tOut.vPos = Out.vPosition;\n\t\t\tOut.vPosition = mul( ViewProjectionMatrix, Out.vPosition );\n",
            "\t\t\tOut.vPos = Out.vPosition;\n"
            "\t\t\tOut.vPosition = mul( ViewProjectionMatrix, float4( GlobeWarp( Out.vPos.xyz ), 1.0f ) );\n", 2)
    return rep(t, "\t\t\tfloat3 vPos = In.vPos.xyz / In.vPos.w;\n",
               "\t\t\tfloat3 vPos = In.vPos.xyz / In.vPos.w;\n\t\t\tclip( GlobeVisible( vPos ) );\n", 6)


def sky(t):
    t = add_include(t, "globe.fxh", "globe_sky.fxh")
    t = rep(t, "\t\t\tfloat3 color = texCUBE( ReflectionCubeMap, normalize( Input.pos - vCamPos ) ).rgb;\n",
            "\t\t\tfloat3 color = texCUBE( ReflectionCubeMap, normalize( Input.pos - vCamPos ) ).rgb;\n"
            "\t\t\tif ( GlobeBlend() > 0.05f )\n"
            "\t\t\t\treturn float4( GlobeSky( color, normalize( Input.pos - vCamPos ) ), 1.0f );\n")
    return rep(t, 'WriteMask = "RED"', 'WriteMask = "RED|GREEN|BLUE|ALPHA"')


def standardfuncs(t):
    # fog is a flat-map effect: fade it out as the globe closes
    return rep(t, "\tfloat vMaxFog = FOG_MAX;\n",
               "\tfloat vMaxFog = FOG_MAX * ( 1.0f - smoothstep( 650.0f, 1800.0f, vCamPos.y ) );\n")


PATCHES = {
    "pdxmap.shader": pdxmap, "pdxwater.shader": pdxwater, "border.shader": border,
    "river.shader": river, "strait.shader": strait, "mapname.shader": mapname,
    "traderoute.shader": traderoute, "arrow.shader": arrow, "particle.shader": particle,
    "tree.shader": tree, "pdxmesh.shader": pdxmesh, "sky.shader": sky,
    "standardfuncsgfx.fxh": standardfuncs,
}


def fxh(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return "Code\n[[\n" + f.read().rstrip() + "\n]]\n"


def generate():
    files = {"globe.fxh": fxh("globe_lib.txt"), "globe_sky.fxh": fxh("globe_sky.txt")}
    for name, patch in PATCHES.items():
        with open(os.path.join(SRC, name), encoding="utf-8", newline="") as f:
            try:
                files[name] = patch(f.read())
            except SystemExit as e:
                raise SystemExit(f"{name}: {e}")
    return files


def main():
    files = generate()
    if "--check" in sys.argv:
        stale = []
        for name, text in files.items():
            path = os.path.join(OUT, name)
            if not os.path.exists(path) or open(path, encoding="utf-8", newline="").read() != text:
                stale.append(name)
        if stale:
            raise SystemExit("out of date: " + ", ".join(stale))
        print("gfx/FX is up to date")
        return
    os.makedirs(OUT, exist_ok=True)
    for name, text in files.items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)
    print(f"wrote {len(files)} files to {OUT}")


if __name__ == "__main__":
    main()
