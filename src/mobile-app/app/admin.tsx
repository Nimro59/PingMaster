import { useState } from 'react';
import { ClubTab } from '@/components/admin/ClubTab';
import { LicenciesTab } from '@/components/admin/LicenciesTab';
import { LiensTab } from '@/components/admin/LiensTab';
import { MembresTab } from '@/components/admin/MembresTab';
import { Empty } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { useClubAdmin, useComptes, useRattachements } from '@/hooks/useAdmin';
import { useLicencies } from '@/hooks/useLicencies';
import { useSession } from '@/hooks/useSession';

type Tab = 'liens' | 'licencies' | 'membres' | 'club';

const TABS: SegOpt<Tab>[] = [
  { key: 'liens', label: 'Demandes' },
  { key: 'licencies', label: 'Licenciés' },
  { key: 'membres', label: 'Membres' },
  { key: 'club', label: 'Club' },
];

const BUREAU: Tab[] = ['liens', 'licencies'];

export default function AdminScreen() {
  const { can } = useSession();
  const isBureau = can('bureau');
  const isAdmin = can('admin');
  const [tab, setTab] = useState<Tab>('liens');
  const [q, setQ] = useState('');
  const liens = useRattachements(isBureau);
  const lic = useLicencies(isBureau);
  const membres = useComptes(isAdmin, q);
  const clubAdm = useClubAdmin(isAdmin);
  const tabs = isAdmin ? TABS : TABS.filter(t => BUREAU.includes(t.key));
  const cur = tabs.some(t => t.key === tab) ? tab : 'liens';

  if (!isBureau) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Administration" />
        <Empty
          icon="lock-closed-outline"
          title="Réservé au bureau"
          sub="Licenciés, rattachements et comptes sont gérés par le bureau du club."
        />
      </Screen>
    );
  }

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Administration">
        {tabs.length > 1 && <Segmented opts={tabs} value={cur} onChange={setTab} />}
      </Header>
      {cur === 'liens' && <LiensTab {...liens} />}
      {cur === 'licencies' && <LicenciesTab {...lic} />}
      {cur === 'membres' && <MembresTab m={membres} q={q} onQ={setQ} />}
      {cur === 'club' && <ClubTab {...clubAdm} />}
    </Screen>
  );
}
