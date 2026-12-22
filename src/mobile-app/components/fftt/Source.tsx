import { StyleSheet, Text } from 'react-native';
import { txt } from '@/constants/theme';
import { sourceFFTT } from '@/utils/fmt';

// FFTT terms: the source and the reception time stand on every page showing its data.
export const Source = ({ maj }: { maj?: string | null }) => <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(maj)}</Text>;

const s = StyleSheet.create({ foot: { textAlign: 'center' } });
