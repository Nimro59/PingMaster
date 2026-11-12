import { useState } from 'react';
import Svg, { Circle, ClipPath, Defs, G, LinearGradient, Path, Polygon, Rect, Stop, Text as SvgText } from 'react-native-svg';
import { C } from '@/constants/theme';
import type { TenueModele } from '@/types';

type Props = { m: TenueModele; face?: 'avant' | 'dos'; nom?: string; numero?: string; width?: number };

const W = 220;
const H = 262;
const OUTLINE = { stroke: C.border, strokeWidth: 1.2, strokeLinejoin: 'round' as const };

// Front neckline dips lower than the back one; the V neckline is drawn as a point.
const NECK = { rond: 'Q110,42 135,20', v: 'L110,48 L135,20', polo: 'Q110,34 135,20' } as const;
const body = (neck: string) => `M85,20 ${neck} L165,32 L158,72 L157,168 Q110,175 63,168 L62,72 L55,32 Z`;
const SLEEVES = ['M55,32 L17,63 L34,90 L62,72 Z', 'M165,32 L203,63 L186,90 L158,72 Z'];
const SHORT = 'M62,182 L158,182 L163,250 Q138,254 114,251 L110,226 L106,251 Q82,254 57,250 Z';

let n = 0;

// The club outfit drawn from its model: jersey (front or back) and shorts. Colours are data, not theme tokens.
export function TenueSvg({ m, face = 'avant', nom, numero, width = 220 }: Props) {
  const [id] = useState(() => `tenue${++n}`);
  const j = m.maillot;
  const sh = m.short;
  const isBack = face === 'dos';
  const neck = isBack ? 'Q110,27 135,20' : NECK[j.col_forme];
  const clip = `${id}-corps`;
  const legs = `${id}-short`;
  const grad = `${id}-degrade`;

  return (
    <Svg width={width} height={(width * H) / W} viewBox={`0 0 ${W} ${H}`}>
      <Defs>
        <ClipPath id={clip}>
          <Path d={body(neck)} />
        </ClipPath>
        <ClipPath id={legs}>
          <Path d={SHORT} />
        </ClipPath>
        <LinearGradient id={grad} x1="0" y1="0" x2="0" y2="1">
          <Stop offset="0" stopColor={j.fond} />
          <Stop offset="1" stopColor={j.motif_couleur} />
        </LinearGradient>
      </Defs>

      {SLEEVES.map(d => (
        <Path key={d} d={d} fill={j.manches} {...OUTLINE} />
      ))}
      <Path d={body(neck)} fill={j.motif === 'degrade' ? `url(#${grad})` : j.fond} />
      <G clipPath={`url(#${clip})`}>
        <Motif motif={j.motif} color={j.motif_couleur} />
      </G>
      <Path d={body(neck)} fill="none" {...OUTLINE} />
      <Col forme={isBack ? 'rond' : j.col_forme} color={j.col} isBack={isBack} />

      {!isBack && !!j.texte && (
        <Floc x={110} y={65} size={Math.min(12, 130 / j.texte.length)} fill={j.texte_couleur} edge={j.fond} text={j.texte.toUpperCase()} />
      )}
      {isBack && !!nom && <Floc x={110} y={64} size={Math.min(14, 120 / nom.length)} fill={j.texte_couleur} edge={j.fond} text={nom.toUpperCase()} />}
      {isBack && !!numero && <Floc x={110} y={124} size={46} fill={j.texte_couleur} edge={j.fond} text={numero} />}

      <Path d={SHORT} fill={sh.fond} />
      <G clipPath={`url(#${legs})`}>
        {sh.motif === 'bande' && (
          <>
            <Polygon points="62,182 71,182 67,252 57,252" fill={sh.motif_couleur} />
            <Polygon points="149,182 158,182 163,252 153,252" fill={sh.motif_couleur} />
          </>
        )}
        {sh.motif === 'cotes' && (
          <>
            <Polygon points="62,182 82,182 80,252 57,252" fill={sh.motif_couleur} />
            <Polygon points="138,182 158,182 163,252 140,252" fill={sh.motif_couleur} />
          </>
        )}
        <Rect x={55} y={182} width={110} height={7} fill={sh.motif === 'uni' ? sh.fond : sh.motif_couleur} opacity={0.9} />
      </G>
      <Path d="M110,190 L110,224" stroke={C.border} strokeWidth={1.2} />
      <Path d={SHORT} fill="none" {...OUTLINE} />
    </Svg>
  );
}

type FlocProps = { x: number; y: number; size: number; fill: string; edge: string; text: string };

// Printed lettering: an outline in the jersey colour keeps it readable over stripes or a sash.
function Floc({ x, y, size, fill, edge, text }: FlocProps) {
  const base = { x, y, fontSize: size, fontWeight: '800' as const, textAnchor: 'middle' as const, letterSpacing: size / 14 };
  return (
    <>
      <SvgText {...base} fill={edge} stroke={edge} strokeWidth={size / 5} strokeLinejoin="round">
        {text}
      </SvgText>
      <SvgText {...base} fill={fill}>
        {text}
      </SvgText>
    </>
  );
}

function Motif({ motif, color }: { motif: TenueModele['maillot']['motif']; color: string }) {
  switch (motif) {
    case 'bande':
      return <Rect x={40} y={80} width={140} height={24} fill={color} />;
    case 'diagonale':
      return <Polygon points="40,14 80,14 200,140 200,184" fill={color} />;
    case 'rayures':
      return (
        <>
          {[66, 88, 110, 132, 154].map(x => (
            <Rect key={x} x={x - 5} y={0} width={10} height={180} fill={color} />
          ))}
        </>
      );
    case 'cotes':
      return (
        <>
          <Rect x={40} y={60} width={34} height={120} fill={color} />
          <Rect x={146} y={60} width={34} height={120} fill={color} />
        </>
      );
    case 'epaules':
      return <Rect x={40} y={0} width={140} height={48} fill={color} />;
    default:
      return null;
  }
}

function Col({ forme, color, isBack }: { forme: TenueModele['maillot']['col_forme']; color: string; isBack: boolean }) {
  if (forme === 'v') return <Path d="M85,20 L110,48 L135,20" fill="none" stroke={color} strokeWidth={5} strokeLinejoin="round" />;
  if (forme === 'polo' && !isBack) {
    return (
      <>
        <Path d="M85,20 L98,40 L110,33 L122,40 L135,20 Q110,30 85,20 Z" fill={color} {...OUTLINE} />
        <Rect x={106} y={33} width={8} height={24} fill={color} />
        <Circle cx={110} cy={42} r={1.6} fill={C.bgMain} />
        <Circle cx={110} cy={51} r={1.6} fill={C.bgMain} />
      </>
    );
  }
  return <Path d={`M85,20 ${isBack ? 'Q110,27 135,20' : 'Q110,42 135,20'}`} fill="none" stroke={color} strokeWidth={5} strokeLinecap="round" />;
}
