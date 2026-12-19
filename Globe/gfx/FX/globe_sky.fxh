Code
[[
// =====================================================================
// Globe: space, atmosphere and the parts of the planet the map does not cover.
// Only sky.shader includes this.  It needs globe.fxh first.
// =====================================================================

float3 GlobeHash3( float3 p )
{
	p = frac( p * float3( 0.1031f, 0.1030f, 0.0973f ) );
	p += dot( p, p.yzx + 33.33f );
	return frac( ( p.xxy + p.yzz ) * p.zyx );
}

float GlobeNoise( float3 p )
{
	float3 i = floor( p );
	float3 f = frac( p );
	f = f * f * ( 3.0f - 2.0f * f );
	float a = GlobeHash3( i ).x;
	float b = GlobeHash3( i + float3( 1.0f, 0.0f, 0.0f ) ).x;
	float c = GlobeHash3( i + float3( 0.0f, 1.0f, 0.0f ) ).x;
	float d = GlobeHash3( i + float3( 1.0f, 1.0f, 0.0f ) ).x;
	float e = GlobeHash3( i + float3( 0.0f, 0.0f, 1.0f ) ).x;
	float g = GlobeHash3( i + float3( 1.0f, 0.0f, 1.0f ) ).x;
	float h = GlobeHash3( i + float3( 0.0f, 1.0f, 1.0f ) ).x;
	float k = GlobeHash3( i + float3( 1.0f, 1.0f, 1.0f ) ).x;
	return lerp( lerp( lerp( a, b, f.x ), lerp( c, d, f.x ), f.y ), lerp( lerp( e, g, f.x ), lerp( h, k, f.x ), f.y ), f.z );
}

float GlobeFbm( float3 p )
{
	float vSum = 0.5f * GlobeNoise( p );
	vSum += 0.25f * GlobeNoise( p * 2.03f + 7.1f );
	vSum += 0.125f * GlobeNoise( p * 4.01f + 3.7f );
	vSum += 0.0625f * GlobeNoise( p * 8.07f + 1.3f );
	return vSum / 0.9375f;
}

// One layer of stars: a grid of cells on the sky, a few of which hold a star.
float3 GlobeStarLayer( float3 vDir, float vScale, float vDensity, float vSize, float vBrightness )
{
	float3 vP = vDir * vScale;
	float3 vCell = floor( vP );
	float3 vRand = GlobeHash3( vCell );
	if ( vRand.x > vDensity )
		return float3( 0.0f, 0.0f, 0.0f );
	float3 vStar = vCell + 0.3f + 0.4f * GlobeHash3( vCell + 7.7f );
	float vDist = length( vP - vStar ) / vSize;
	float3 vTint = lerp( float3( 0.72f, 0.82f, 1.0f ), float3( 1.0f, 0.86f, 0.70f ), vRand.z );
	return vTint * exp( -vDist * vDist ) * ( 0.35f + 0.65f * vRand.y * vRand.y ) * vBrightness;
}

float3 GlobeSpace( float3 vDir )
{
	float3 vColor = float3( 0.004f, 0.006f, 0.014f );
	// faint band of haze, and a little colour in it
	float vPlane = dot( vDir, normalize( float3( 0.35f, 0.85f, -0.4f ) ) );
	float vBand = exp( -vPlane * vPlane / 0.03f );
	float vCloud = GlobeFbm( vDir * 3.0f );
	vColor += float3( 0.020f, 0.024f, 0.045f ) * vBand * ( 0.4f + 0.9f * vCloud );
	vColor += GlobeStarLayer( vDir, 60.0f, 0.045f, 0.11f, 1.5f );
	vColor += GlobeStarLayer( vDir, 140.0f, 0.03f, 0.13f, 1.0f );
	vColor += GlobeStarLayer( vDir, 40.0f, 0.012f, 0.07f, 2.4f );
	return vColor;
}

float GlobeAngle( float vY, float vX )
{
	float vA = atan( vY / ( abs( vX ) < 0.00001f ? 0.00001f : vX ) );
	return vX < 0.0f ? vA + ( vY >= 0.0f ? GLOBE_PI : -GLOBE_PI ) : vA;
}

// A point of the planet that is not covered by map geometry (the polar caps,
// the southern ocean, the gaps at the seams), given its outward direction.
// Water uses the same colours as the map's water; above the top edge of the
// map the arctic simply carries on as ice.
float3 GlobePlanet( float3 vNormal, float3 vToEye )
{
	float vTilt = GlobeFocusLatitude();
	float3 vPlanet = float3( vNormal.x, vNormal.y * sin( vTilt ) + vNormal.z * cos( vTilt ), vNormal.y * cos( vTilt ) - vNormal.z * sin( vTilt ) );
	float vLat = asin( clamp( vPlanet.y, -1.0f, 1.0f ) );

	// which column of the map this meridian is, and how far north it reaches there
	float vLon = GlobeAngle( vPlanet.x, vPlanet.z ) / max( GlobeBlend(), GLOBE_MIN_BLEND );
	float vColumn = GlobeFocus().x + vLon * GlobeRadiusFull();
	vColumn -= floor( vColumn / GlobeMapWidth() ) * GlobeMapWidth();
	float vEdge = GlobeLatitude( vColumn, GlobeMapHeight() );

	float vNoise = GlobeFbm( vNormal * 7.0f ) - 0.5f;
	float vNorth = smoothstep( 0.0f, 0.08f, vLat - vEdge + 0.06f - vNoise * 0.10f );
	float vSouth = smoothstep( 0.0f, 0.10f, -vLat - radians( 67.0f ) - vNoise * 0.12f );
	float vIce = saturate( vNorth + vSouth );

	float vFrost = GlobeFbm( vNormal * 22.0f );
	float3 vSnow = lerp( float3( 0.60f, 0.69f, 0.80f ), float3( 0.84f, 0.90f, 0.96f ), vFrost );
	float3 vSea = GlobeSea( GlobeSeaColor( 0.4f ), vNormal, vToEye );

	float3 vSun = GlobeSunDir( vToEye );
	float vRim = GlobeRim( vNormal, vToEye );
	float3 vIceLit = vSnow * GlobeLight( vNormal, vSun ) + GLOBE_ATMOSPHERE * vRim * 0.4f;
	return lerp( vSea, vIceLit, vIce );
}

// vVanilla is the stock sky, vRay the unit view ray.
float3 GlobeSky( float3 vVanilla, float3 vRay )
{
	float vBlend = GlobeBlend();
	float vSpaceWeight = smoothstep( 0.05f, 0.30f, vBlend );
	float vPlanetWeight = smoothstep( 0.45f, 0.80f, vBlend );

	float3 vColor = GlobeSpace( vRay );

	float3 vOffset = vCamPos - GlobeCenter();
	float vRadius = GlobeRadius();
	float vAlong = dot( vOffset, vRay );
	float vDisc = vAlong * vAlong - dot( vOffset, vOffset ) + vRadius * vRadius;

	if ( vDisc >= 0.0f && vAlong < 0.0f )
	{
		float3 vHit = vOffset + vRay * ( -vAlong - sqrt( vDisc ) );
		float3 vNormal = normalize( vHit );
		vColor = lerp( vColor, GlobePlanet( vNormal, -vRay ), vPlanetWeight );
	}
	else if ( vAlong < 0.0f )
	{
		// glow around the limb, brighter on the lit side
		float3 vClosest = vOffset - vRay * vAlong;
		float vMiss = length( vClosest );
		float vHeight = max( vMiss - vRadius, 0.0f ) / ( vRadius * 0.06f );
		float3 vNormal = vClosest / max( vMiss, 0.001f );
		float vLit = 0.35f + 0.65f * smoothstep( -0.3f, 0.6f, dot( vNormal, GlobeSunDir( -vRay ) ) );
		vColor += GLOBE_ATMOSPHERE * 1.6f * exp( -vHeight * 1.6f ) * vLit * vPlanetWeight;
	}
	return lerp( vVanilla, vColor, vSpaceWeight );
}
]]
