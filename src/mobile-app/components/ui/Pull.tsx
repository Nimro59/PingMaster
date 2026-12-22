import { RefreshControl } from 'react-native';
import { C } from '@/constants/theme';

export const pull = (refreshing: boolean, onRefresh: () => void) => (
  <RefreshControl
    refreshing={refreshing}
    onRefresh={onRefresh}
    tintColor={C.primary}
    colors={[C.primary]}
    progressBackgroundColor={C.bgElevated}
  />
);
