import type { ReactNode } from 'react';
import { useState } from 'react';
import {
  AppShell,
  Burger,
  Group,
  NavLink,
  Text,
  Avatar,
  Menu,
  UnstyledButton,
} from '@mantine/core';
import {
  IconPhoto,
  IconFileTypePdf,
  IconVideo,
  IconSparkles,
  IconChartBar,
  IconLogout,
  IconHome,
} from '@tabler/icons-react';
import { useAuth } from '../context/AuthContext';

interface LayoutProps {
  children: ReactNode;
  currentPage: string;
  onNavigate: (page: string) => void;
}

const navItems = [
  { label: 'Dashboard', icon: IconHome, value: 'dashboard' },
  { label: 'Images', icon: IconPhoto, value: 'images' },
  { label: 'PDFs', icon: IconFileTypePdf, value: 'pdfs' },
  { label: 'Videos', icon: IconVideo, value: 'videos' },
  { label: 'AI Editor', icon: IconSparkles, value: 'ai' },
  { label: 'Usage', icon: IconChartBar, value: 'usage' },
];

export function Layout({ children, currentPage, onNavigate }: LayoutProps) {
  const [opened, setOpened] = useState(false);
  const { user, logout } = useAuth();

  const initials = user?.name
    ?.split(' ')
    .map((n) => n[0])
    .join('')
    .toUpperCase() || '?';

  return (
    <AppShell
      header={{ height: 60 }}
      navbar={{
        width: 250,
        breakpoint: 'sm',
        collapsed: { mobile: !opened },
      }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group>
            <Burger
              opened={opened}
              onClick={() => setOpened(!opened)}
              hiddenFrom="sm"
              size="sm"
            />
            <Text size="lg" fw={700}>
              Media Toolkit
            </Text>
          </Group>

          <Group>
            <Menu shadow="md" width={200}>
              <Menu.Target>
                <UnstyledButton>
                  <Group gap="xs">
                    <Avatar color="blue" radius="xl" size="sm">
                      {initials}
                    </Avatar>
                    <Text size="sm" visibleFrom="sm">
                      {user?.name}
                    </Text>
                  </Group>
                </UnstyledButton>
              </Menu.Target>

              <Menu.Dropdown>
                <Menu.Label>{user?.email}</Menu.Label>
                <Menu.Label>Domain: {user?.domain}</Menu.Label>
                <Menu.Divider />
                <Menu.Item
                  color="red"
                  leftSection={<IconLogout size={14} />}
                  onClick={logout}
                >
                  Logout
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="md">
        {navItems.map((item) => (
          <NavLink
            key={item.value}
            label={item.label}
            leftSection={<item.icon size={18} />}
            active={currentPage === item.value}
            onClick={() => {
              onNavigate(item.value);
              setOpened(false);
            }}
            mb={4}
          />
        ))}
      </AppShell.Navbar>

      <AppShell.Main>{children}</AppShell.Main>
    </AppShell>
  );
}
