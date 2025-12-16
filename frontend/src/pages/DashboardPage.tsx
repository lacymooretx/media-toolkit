import { useEffect, useState, useCallback } from 'react';
import {
  Container,
  Title,
  SimpleGrid,
  Paper,
  Text,
  Group,
  ThemeIcon,
  Stack,
  Loader,
  Center,
} from '@mantine/core';
import {
  IconPhoto,
  IconFileTypePdf,
  IconVideo,
  IconSparkles,
  IconFiles,
  IconCoin,
} from '@tabler/icons-react';
import { analyticsApi, uploadApi } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { UsageStats, UploadedFile } from '../types';
import { FileList } from '../components/FileList';

interface StatCardProps {
  title: string;
  value: string | number;
  icon: React.FC<{ size?: number | string }>;
  color: string;
}

function StatCard({ title, value, icon: Icon, color }: StatCardProps) {
  return (
    <Paper p="md" withBorder>
      <Group>
        <ThemeIcon size="lg" radius="md" variant="light" color={color}>
          <Icon size={20} />
        </ThemeIcon>
        <div>
          <Text size="xs" c="dimmed" tt="uppercase" fw={700}>
            {title}
          </Text>
          <Text fw={700} size="xl">
            {value}
          </Text>
        </div>
      </Group>
    </Paper>
  );
}

export function DashboardPage() {
  const { user } = useAuth();
  const [stats, setStats] = useState<UsageStats | null>(null);
  const [files, setFiles] = useState<UploadedFile[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [statsData, filesData] = await Promise.all([
          analyticsApi.getUsage(),
          uploadApi.listFiles(),
        ]);
        setStats(statsData);
        setFiles(filesData);
      } catch (error) {
        console.error('Error fetching dashboard data:', error);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, []);

  const handleDownload = useCallback(async (key: string) => {
    try {
      const url = await uploadApi.getDownloadUrl(key);
      window.open(url, '_blank');
    } catch (error) {
      console.error('Error getting download URL:', error);
    }
  }, []);

  const handleDelete = useCallback(async (key: string) => {
    try {
      await uploadApi.deleteFile(key);
      setFiles((prev) => prev.filter((f) => f.key !== key));
    } catch (error) {
      console.error('Error deleting file:', error);
    }
  }, []);

  if (loading) {
    return (
      <Center h={400}>
        <Loader size="lg" />
      </Center>
    );
  }

  return (
    <Container size="lg">
      <Stack gap="xl">
        <div>
          <Title order={2}>Welcome, {user?.name?.split(' ')[0]}</Title>
          <Text c="dimmed">Here's your activity overview</Text>
        </div>

        <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
          <StatCard
            title="Total Operations"
            value={stats?.total_operations || 0}
            icon={IconFiles}
            color="blue"
          />
          <StatCard
            title="AI Operations"
            value={stats?.ai_operations || 0}
            icon={IconSparkles}
            color="violet"
          />
          <StatCard
            title="AI Cost"
            value={`$${stats?.ai_cost_usd || '0.00'}`}
            icon={IconCoin}
            color="green"
          />
          <StatCard
            title="Files"
            value={files.length}
            icon={IconPhoto}
            color="orange"
          />
        </SimpleGrid>

        <SimpleGrid cols={{ base: 1, lg: 2 }}>
          <Paper p="md" withBorder>
            <Title order={4} mb="md">
              Quick Actions
            </Title>
            <SimpleGrid cols={2}>
              <Paper p="sm" withBorder style={{ cursor: 'pointer' }}>
                <Group>
                  <ThemeIcon size="md" variant="light" color="blue">
                    <IconPhoto size={16} />
                  </ThemeIcon>
                  <Text size="sm">Convert Images</Text>
                </Group>
              </Paper>
              <Paper p="sm" withBorder style={{ cursor: 'pointer' }}>
                <Group>
                  <ThemeIcon size="md" variant="light" color="red">
                    <IconFileTypePdf size={16} />
                  </ThemeIcon>
                  <Text size="sm">Merge PDFs</Text>
                </Group>
              </Paper>
              <Paper p="sm" withBorder style={{ cursor: 'pointer' }}>
                <Group>
                  <ThemeIcon size="md" variant="light" color="orange">
                    <IconVideo size={16} />
                  </ThemeIcon>
                  <Text size="sm">Extract Audio</Text>
                </Group>
              </Paper>
              <Paper p="sm" withBorder style={{ cursor: 'pointer' }}>
                <Group>
                  <ThemeIcon size="md" variant="light" color="violet">
                    <IconSparkles size={16} />
                  </ThemeIcon>
                  <Text size="sm">Generate AI Image</Text>
                </Group>
              </Paper>
            </SimpleGrid>
          </Paper>

          <Paper p="md" withBorder>
            <Title order={4} mb="md">
              Recent Files
            </Title>
            <FileList
              files={files.slice(0, 5)}
              onDownload={handleDownload}
              onDelete={handleDelete}
              title=""
            />
          </Paper>
        </SimpleGrid>
      </Stack>
    </Container>
  );
}
