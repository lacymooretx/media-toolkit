import { useEffect, useState } from 'react';
import {
  Container,
  Title,
  Stack,
  Paper,
  Text,
  Group,
  SimpleGrid,
  ThemeIcon,
  Button,
  Select,
  Loader,
  Center,
  Table,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import {
  IconFiles,
  IconSparkles,
  IconCoin,
  IconDownload,
  IconTrendingUp,
} from '@tabler/icons-react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
} from 'recharts';
import { analyticsApi } from '../api/client';
import type { UsageStats, UsageTrend } from '../types';

interface StatCardProps {
  title: string;
  value: string | number;
  icon: React.FC<{ size?: number | string }>;
  color: string;
  description?: string;
}

function StatCard({ title, value, icon: Icon, color, description }: StatCardProps) {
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
          {description && (
            <Text size="xs" c="dimmed">
              {description}
            </Text>
          )}
        </div>
      </Group>
    </Paper>
  );
}

export function UsagePage() {
  const [stats, setStats] = useState<UsageStats | null>(null);
  const [trends, setTrends] = useState<UsageTrend[]>([]);
  const [loading, setLoading] = useState(true);
  const [trendDays, setTrendDays] = useState<string>('30');
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    const fetchData = async () => {
      setLoading(true);
      try {
        const [statsData, trendsData] = await Promise.all([
          analyticsApi.getUsage(),
          analyticsApi.getTrends(Number(trendDays)),
        ]);
        setStats(statsData);
        setTrends(trendsData);
      } catch (error) {
        console.error('Error fetching usage data:', error);
        notifications.show({
          title: 'Error',
          message: 'Failed to load usage data',
          color: 'red',
        });
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [trendDays]);

  const handleExport = async (format: 'csv' | 'json') => {
    setExporting(true);
    try {
      const blob = await analyticsApi.exportData(format);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `usage-export.${format}`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);

      notifications.show({
        title: 'Export Complete',
        message: `Usage data exported as ${format.toUpperCase()}`,
        color: 'green',
      });
    } catch (error) {
      notifications.show({
        title: 'Export Failed',
        message: 'Could not export usage data',
        color: 'red',
      });
    } finally {
      setExporting(false);
    }
  };

  if (loading) {
    return (
      <Center h={400}>
        <Loader size="lg" />
      </Center>
    );
  }

  const formattedTrends = trends.map((t) => ({
    ...t,
    date: new Date(t.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
    ai_cost: Number(t.ai_cost),
  }));

  return (
    <Container size="lg">
      <Stack gap="xl">
        <Group justify="space-between">
          <div>
            <Title order={2}>Usage Analytics</Title>
            <Text c="dimmed">Track your operations and costs</Text>
          </div>
          <Group>
            <Button
              variant="light"
              leftSection={<IconDownload size={16} />}
              onClick={() => handleExport('csv')}
              loading={exporting}
            >
              Export CSV
            </Button>
            <Button
              variant="light"
              leftSection={<IconDownload size={16} />}
              onClick={() => handleExport('json')}
              loading={exporting}
            >
              Export JSON
            </Button>
          </Group>
        </Group>

        <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
          <StatCard
            title="Total Operations"
            value={stats?.total_operations || 0}
            icon={IconFiles}
            color="blue"
            description="All file operations"
          />
          <StatCard
            title="AI Operations"
            value={stats?.ai_operations || 0}
            icon={IconSparkles}
            color="violet"
            description="Image generation & edits"
          />
          <StatCard
            title="AI Cost"
            value={`$${stats?.ai_cost_usd || '0.00'}`}
            icon={IconCoin}
            color="green"
            description="Estimated API costs"
          />
          <StatCard
            title="Storage Used"
            value={formatBytes(stats?.storage_bytes || 0)}
            icon={IconTrendingUp}
            color="orange"
            description="Total file storage"
          />
        </SimpleGrid>

        <Paper p="md" withBorder>
          <Group justify="space-between" mb="md">
            <Title order={4}>Operations Trend</Title>
            <Select
              value={trendDays}
              onChange={(v) => v && setTrendDays(v)}
              data={[
                { value: '7', label: 'Last 7 days' },
                { value: '30', label: 'Last 30 days' },
                { value: '90', label: 'Last 90 days' },
              ]}
              w={150}
            />
          </Group>

          {formattedTrends.length > 0 ? (
            <ResponsiveContainer width="100%" height={300}>
              <LineChart data={formattedTrends}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="date" />
                <YAxis />
                <Tooltip />
                <Line
                  type="monotone"
                  dataKey="operations"
                  stroke="var(--mantine-color-blue-6)"
                  name="Total Operations"
                  strokeWidth={2}
                />
                <Line
                  type="monotone"
                  dataKey="ai_operations"
                  stroke="var(--mantine-color-violet-6)"
                  name="AI Operations"
                  strokeWidth={2}
                />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <Text c="dimmed" ta="center" py="xl">
              No data available for the selected period
            </Text>
          )}
        </Paper>

        <Paper p="md" withBorder>
          <Title order={4} mb="md">
            AI Cost Trend
          </Title>

          {formattedTrends.length > 0 ? (
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={formattedTrends}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="date" />
                <YAxis tickFormatter={(v) => `$${v.toFixed(2)}`} />
                <Tooltip formatter={(v: number) => [`$${v.toFixed(4)}`, 'Cost']} />
                <Bar dataKey="ai_cost" fill="var(--mantine-color-green-6)" name="AI Cost" />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <Text c="dimmed" ta="center" py="xl">
              No cost data available
            </Text>
          )}
        </Paper>

        <Paper p="md" withBorder>
          <Title order={4} mb="md">
            Recent Activity
          </Title>

          {formattedTrends.length > 0 ? (
            <Table>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Date</Table.Th>
                  <Table.Th>Operations</Table.Th>
                  <Table.Th>AI Operations</Table.Th>
                  <Table.Th>AI Cost</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {formattedTrends.slice(0, 10).map((trend, i) => (
                  <Table.Tr key={i}>
                    <Table.Td>{trend.date}</Table.Td>
                    <Table.Td>{trend.operations}</Table.Td>
                    <Table.Td>{trend.ai_operations}</Table.Td>
                    <Table.Td>${trend.ai_cost.toFixed(4)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          ) : (
            <Text c="dimmed" ta="center" py="xl">
              No recent activity
            </Text>
          )}
        </Paper>
      </Stack>
    </Container>
  );
}

function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(2))} ${sizes[i]}`;
}
