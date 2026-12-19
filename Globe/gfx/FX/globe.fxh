Code
[[
// =====================================================================
// Globe: bends the flat EU4 map onto a sphere as the camera zooms out.
// Inserted into standardfuncsgfx.fxh by tools/build.py, so every world
// shader that already includes it (terrain, water, borders, rivers, meshes,
// trees, names, trade routes ...) can call these.
//
// Shared by vertex and pixel stages: no derivatives, no samplers.
// Below GLOBE_CAM_CURVE every function is the identity, so the map plays
// exactly like vanilla.  Tune the zoom thresholds and the look here.
//
// Frame used throughout: x = east, y = up (away from the sea), z = north,
// exactly like the flat map.  "Focus" is the map point under the screen
// centre; the sphere is tangent to the sea plane there and then wraps away.
// =====================================================================

static const float GLOBE_PI            = 3.14159265f;

// Camera height (world units) at which each stage starts / ends.
static const float GLOBE_CAM_OCEAN     = 450.0f;    // water starts to turn into globe ocean
static const float GLOBE_CAM_CURVE     = 650.0f;    // the map starts to bend
static const float GLOBE_CAM_FULL      = 1800.0f;   // a complete sphere
static const float GLOBE_MIN_BLEND     = 0.02f;

static const float GLOBE_SEA_LEVEL     = 19.0f;     // WATER_HEIGHT in pdxmap.fxh

// How the stock map sits on the real planet.  It is a Miller projection with
// the radius MAP_SIZE_X / 2pi, but the Old World and the Americas were drawn
// with their own equators (in rows from the bottom of the map) and stitched
// together in the Atlantic; the dateline wraps through the Pacific.
static const float GLOBE_GREENWICH_X   = 2805.0f;   // x of 0 degrees longitude
static const float GLOBE_EQUATOR_OLD   = 659.0f;    // equator row of Europe, Africa, Asia
static const float GLOBE_EQUATOR_NEW   = 869.0f;    // equator row of the Americas
static const float GLOBE_ATLANTIC_FROM = 2280.0f;   // x where the Americas end ...
static const float GLOBE_ATLANTIC_TO   = 2420.0f;   // ... and the Old World begins
static const float GLOBE_PACIFIC_FROM  = 5330.0f;   // seam across the east edge ...
static const float GLOBE_PACIFIC_TO    = 300.0f;    // ... into the west edge

// Looks.
static const float3 GLOBE_ATMOSPHERE   = float3( 0.10f, 0.26f, 0.55f );

float GlobeMapWidth()  { return float( MAP_SIZE_X ); }
float GlobeMapHeight() { return float( MAP_SIZE_Y ); }

// Map units per radian of longitude.
float GlobeRadiusFull() { return GlobeMapWidth() / ( 2.0f * GLOBE_PI ); }

// 0 = flat map, 1 = whole sphere.
float GlobeBlend() { return smoothstep( GLOBE_CAM_CURVE, GLOBE_CAM_FULL, vCamPos.y ); }

// Water turns into the stylised ocean a little before the land bends.
float GlobeOceanWeight() { return smoothstep( GLOBE_CAM_OCEAN, GLOBE_CAM_CURVE, vCamPos.y ); }

// 0 = flat shading, 1 = lit sphere.
float GlobeShadeWeight() { return smoothstep( 0.3f, 0.9f, GlobeBlend() ); }

// Between flat and full the sphere is bigger than the planet (a gentle bulge);
// angles are scaled by the blend so distances along the surface stay true.
float GlobeRadius() { return GlobeRadiusFull() / max( GlobeBlend(), GLOBE_MIN_BLEND ); }

// Latitudes become real once the globe is mostly closed.
float GlobeGeo() { return smoothstep( 0.5f, 1.0f, GlobeBlend() ); }

// Row of the equator at map column x.
float GlobeEquatorRow( float vX )
{
	float vEquator = lerp( GLOBE_EQUATOR_NEW, GLOBE_EQUATOR_OLD, smoothstep( GLOBE_ATLANTIC_FROM, GLOBE_ATLANTIC_TO, vX ) );

	float vSpan = GlobeMapWidth() - GLOBE_PACIFIC_FROM + GLOBE_PACIFIC_TO;
	float vPhase = -1.0f;
	if ( vX >= GLOBE_PACIFIC_FROM )
		vPhase = ( vX - GLOBE_PACIFIC_FROM ) / vSpan;
	else if ( vX < GLOBE_PACIFIC_TO )
		vPhase = ( vX + GlobeMapWidth() - GLOBE_PACIFIC_FROM ) / vSpan;
	if ( vPhase >= 0.0f )
		vEquator = lerp( GLOBE_EQUATOR_OLD, GLOBE_EQUATOR_NEW, smoothstep( 0.0f, 1.0f, vPhase ) );
	return vEquator;
}

// Radians north of the equator for a point of the flat map (Miller, inverted).
float GlobeLatitude( float vX, float vRow )
{
	float vProjected = ( clamp( vRow, 0.0f, GlobeMapHeight() ) - GlobeEquatorRow( vX ) ) / GlobeRadiusFull();
	return 2.5f * atan( exp( 0.8f * vProjected ) ) - 0.625f * GLOBE_PI;
}

// Map point under the screen centre.
float2 GlobeFocus()
{
	float3 vDir = normalize( vCamLookAtDir );
	float vT = max( 0.0f, vCamPos.y - GLOBE_SEA_LEVEL ) / max( 0.05f, -vDir.y );
	float2 vFocus = vCamPos.xz + vDir.xz * vT;
	vFocus.y = clamp( vFocus.y, 0.0f, GlobeMapHeight() );
	return vFocus;
}

float GlobeFocusLatitude()
{
	float2 vFocus = GlobeFocus();
	return GlobeLatitude( vFocus.x, vFocus.y ) * GlobeGeo();
}

// Outward direction of the sphere at a flat map point, in the frame above.
float3 GlobeNormal( float3 vFlatPos )
{
	float vScale = max( GlobeBlend(), GLOBE_MIN_BLEND );
	float vGeo = GlobeGeo();
	float2 vFocus = GlobeFocus();
	float vArc = GlobeRadiusFull();

	float vLon = ( vFlatPos.x - vFocus.x ) / vArc;
	vLon -= floor( vLon / ( 2.0f * GLOBE_PI ) + 0.5f ) * 2.0f * GLOBE_PI;
	vLon *= vScale;

	float vFocusLat = GlobeLatitude( vFocus.x, vFocus.y );
	float vDeltaLat = lerp( ( vFlatPos.z - vFocus.y ) / vArc, GlobeLatitude( vFlatPos.x, vFlatPos.z ) - vFocusLat, vGeo ) * vScale;
	float vLat = vFocusLat * vGeo + vDeltaLat;

	// Planet axes first, then tilt so that the focus ends up straight up.
	float3 vP = float3( cos( vLat ) * sin( vLon ), sin( vLat ), cos( vLat ) * cos( vLon ) );
	float vTilt = vFocusLat * vGeo;
	float3 vUp = float3( 0.0f, sin( vTilt ), cos( vTilt ) );
	float3 vNorth = float3( 0.0f, cos( vTilt ), -sin( vTilt ) );
	return normalize( float3( vP.x, dot( vP, vUp ), dot( vP, vNorth ) ) );
}

// Where a flat map point ends up in the world.
float3 GlobeWarp( float3 vFlatPos )
{
	float vBlend = GlobeBlend();
	if ( vBlend <= 0.0f )
		return vFlatPos;
	float2 vFocus = GlobeFocus();
	float3 vNormal = GlobeNormal( vFlatPos );
	float3 vOffset = ( vNormal - float3( 0.0f, 1.0f, 0.0f ) ) * GlobeRadius() + vNormal * ( vFlatPos.y - GLOBE_SEA_LEVEL );
	float3 vCurved = float3( vFocus.x, GLOBE_SEA_LEVEL, vFocus.y ) + vOffset;
	return lerp( vFlatPos, vCurved, saturate( vBlend / GLOBE_MIN_BLEND ) );
}

float3 GlobeCenter()
{
	float2 vFocus = GlobeFocus();
	return float3( vFocus.x, GLOBE_SEA_LEVEL - GlobeRadius(), vFocus.y );
}

// > 0 when the point faces the camera.
float GlobeFacing( float3 vFlatPos )
{
	if ( GlobeBlend() <= 0.0f )
		return 1.0f;
	return dot( GlobeNormal( vFlatPos ), normalize( vCamPos - GlobeWarp( vFlatPos ) ) );
}

// clip( GlobeVisible( flatPos ) ): drops the far side and anything beyond the map rows.
float GlobeVisible( float3 vFlatPos )
{
	if ( GlobeBlend() <= 0.0f )
		return 1.0f;
	float vRows = min( vFlatPos.z + 2.0f, GlobeMapHeight() + 2.0f - vFlatPos.z );
	return min( vRows, GlobeFacing( vFlatPos ) );
}

// Light comes from over the viewer's left shoulder, so the middle of the disc is
// bright and the limb falls away; it follows the camera, there is no night.
float3 GlobeSunDir( float3 vToEye )
{
	return normalize( vToEye + float3( -0.6f, 0.35f, 0.45f ) );
}

float GlobeLight( float3 vNormal, float3 vSun )
{
	return lerp( 0.34f, 1.08f, smoothstep( -0.15f, 0.65f, dot( vNormal, vSun ) ) );
}

float GlobeRim( float3 vNormal, float3 vToEye )
{
	return pow( 1.0f - saturate( dot( vNormal, vToEye ) ), 3.0f );
}

// Light and atmosphere for land, trees and so on.
float3 GlobeShade( float3 vColor, float3 vFlatPos )
{
	float vWeight = GlobeShadeWeight();
	if ( vWeight <= 0.0f )
		return vColor;
	float3 vNormal = GlobeNormal( vFlatPos );
	float3 vToEye = normalize( vCamPos - GlobeWarp( vFlatPos ) );
	float3 vSun = GlobeSunDir( vToEye );
	float3 vLit = vColor * GlobeLight( vNormal, vSun ) + GLOBE_ATMOSPHERE * GlobeRim( vNormal, vToEye ) * 0.5f;
	return lerp( vColor, vLit, vWeight );
}

// 0 = open ocean, 1 = shallows.
float3 GlobeSeaColor( float vShallow )
{
	return lerp( float3( 0.020f, 0.095f, 0.210f ), float3( 0.050f, 0.250f, 0.350f ), saturate( vShallow ) );
}

// Lit sea from the given colour, normal and directions.  The sky shader uses it
// for the parts of the planet the map does not reach, so they match the water.
float3 GlobeSea( float3 vColor, float3 vNormal, float3 vToEye )
{
	float3 vSun = GlobeSunDir( vToEye );
	float vRim = GlobeRim( vNormal, vToEye );
	float vGlint = pow( saturate( dot( vNormal, normalize( vSun + vToEye ) ) ), 140.0f );
	return vColor * GlobeLight( vNormal, vSun ) * ( 1.0f - 0.25f * vRim )
		+ GLOBE_ATMOSPHERE * vRim * 0.55f
		+ float3( 1.0f, 0.93f, 0.8f ) * vGlint * 0.18f;
}

float3 GlobeOcean( float3 vFlatPos, float vShallow )
{
	return GlobeSea( GlobeSeaColor( vShallow ), GlobeNormal( vFlatPos ), normalize( vCamPos - GlobeWarp( vFlatPos ) ) );
}

// Final colour of a water pixel.
float3 GlobeWater( float3 vColor, float3 vFlatPos, float vShallow )
{
	float vWeight = GlobeOceanWeight();
	if ( vWeight <= 0.0f )
		return vColor;
	return lerp( vColor, GlobeOcean( vFlatPos, vShallow ), vWeight );
}
]]
