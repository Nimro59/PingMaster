import { useMemo } from 'react';
import Svg, { Circle, G, Line, Polygon, Rect, Text as SvgText } from 'react-native-svg';
import type { Exercice } from '@/constants/exercices';
import { C } from '@/constants/theme';
import { avant, FILET, pointe, TABLE, trajets, VUE, type Trajet } from '@/utils/echange';

type Props = { e: Exercice; isGaucher: boolean; width: number; isMini?: boolean; step?: number | null };

const R = 10;
const BAS = VUE.h - 6;

// The exchange drawn on the table: my shots in full lines and discs, my partner's in dashes and rings. isMini: the lines alone,
// for a list. step: the shot being played.
export function Schema({ e, isGaucher, width, isMini, step }: Props) {
  const l = useMemo(() => trajets(e, isGaucher), [e, isGaucher]);
  const vue = isMini ? `${TABLE.x - 6} ${TABLE.y - 6} ${TABLE.w + 12} ${TABLE.h + 12}` : `0 0 ${VUE.w} ${VUE.h}`;
  const height = isMini ? (width * (TABLE.h + 12)) / (TABLE.w + 12) : (width * VUE.h) / VUE.w;
  const cote = (x: number, t: string) => (
    <SvgText x={x} y={BAS} fill={C.textSub} fontSize={11.5} textAnchor="middle">
      {t}
    </SvgText>
  );

  return (
    <Svg width={width} height={height} viewBox={vue}>
      <Rect x={TABLE.x} y={TABLE.y} width={TABLE.w} height={TABLE.h} rx={2} fill={C.table} stroke={C.ball} strokeWidth={isMini ? 6 : 3} />
      <Line
        x1={TABLE.x + TABLE.w / 2}
        x2={TABLE.x + TABLE.w / 2}
        y1={TABLE.y}
        y2={TABLE.y + TABLE.h}
        stroke={C.ball}
        strokeWidth={1}
        opacity={0.55}
      />
      <Line x1={TABLE.x - 6} x2={TABLE.x + TABLE.w + 6} y1={FILET} y2={FILET} stroke={C.ball} strokeWidth={isMini ? 8 : 4} />
      {l.map(t => (
        <Trait key={t.n} t={t} isMini={isMini} isOff={step != null && step !== t.n} />
      ))}
      {!isMini && (
        <G>
          {l.map(t => (
            <Numero key={t.n} t={t} isOff={step != null && step !== t.n} />
          ))}
          {!e.isSeul && (
            <SvgText x={VUE.w / 2} y={16} fill={C.textSub} fontSize={11.5} textAnchor="middle">
              ton partenaire
            </SvgText>
          )}
          {cote(isGaucher ? VUE.w - 44 : 44, 'ton revers')}
          {cote(isGaucher ? 44 : VUE.w - 44, 'ton coup droit')}
        </G>
      )}
    </Svg>
  );
}

function Trait({ t, isMini, isOff }: { t: Trajet; isMini?: boolean; isOff: boolean }) {
  const r = isMini ? 0 : R + 2;
  const stroke = t.moi ? C.ball : C.tableSub;
  const trait = (a: Trajet['a'], k: string) => {
    const fin = avant({ de: t.de, a }, isMini ? 0 : r + 6);
    return (
      <G key={k} opacity={isOff ? 0.35 : k === 'ou' ? 0.75 : 1}>
        <Line
          x1={t.de.x}
          y1={t.de.y}
          x2={fin.x}
          y2={fin.y}
          stroke={stroke}
          strokeWidth={isMini ? (t.moi ? 9 : 5) : t.moi ? 2.6 : 1.6}
          strokeDasharray={t.moi ? undefined : isMini ? '14 12' : '5 5'}
          strokeLinecap="round"
        />
        {!isMini && <Polygon points={pointe({ de: t.de, a }, r)} fill={stroke} />}
      </G>
    );
  };
  return (
    <>
      {trait(t.a, 'a')}
      {!!t.ou && trait(t.ou, 'ou')}
    </>
  );
}

function Numero({ t, isOff }: { t: Trajet; isOff: boolean }) {
  const disc = ({ x, y }: Trajet['a'], k: string) => (
    <G key={k} opacity={isOff ? 0.45 : 1}>
      <Circle cx={x} cy={y} r={R} fill={t.moi ? C.ball : C.table} stroke={t.moi ? C.ball : C.tableSub} strokeWidth={1.6} />
      <SvgText x={x} y={y + 4.4} fill={t.moi ? C.bgMain : C.white} fontSize={12.5} fontWeight="700" textAnchor="middle">
        {t.n}
      </SvgText>
    </G>
  );
  return (
    <>
      {disc(t.a, 'a')}
      {!!t.ou && disc(t.ou, 'ou')}
    </>
  );
}
