import { StyleProp, ViewStyle } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import type { Role } from '@/types';
import { roleLabel, roleTone } from '@/utils/roles';

export function RoleBadge({ role, style }: { role: Role; style?: StyleProp<ViewStyle> }) {
  return <Badge label={roleLabel[role] ?? role} tone={roleTone[role] ?? 'muted'} style={style} />;
}
