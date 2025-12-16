import { Paper, Text, Group, Progress, Badge, Button, Stack, Loader } from '@mantine/core';
import { IconDownload, IconCheck, IconX } from '@tabler/icons-react';
import type { JobStatus } from '../types';

interface JobListProps {
  jobs: JobStatus[];
  onDownload: (jobId: string) => void;
  onRemove: (jobId: string) => void;
  title?: string;
}

function getStatusColor(status: JobStatus['status']) {
  switch (status) {
    case 'completed':
      return 'green';
    case 'failed':
      return 'red';
    case 'processing':
      return 'blue';
    default:
      return 'gray';
  }
}

function getStatusLabel(status: JobStatus['status']) {
  switch (status) {
    case 'completed':
      return 'Completed';
    case 'failed':
      return 'Failed';
    case 'processing':
      return 'Processing';
    default:
      return 'Pending';
  }
}

export function JobList({ jobs, onDownload, onRemove, title = 'Jobs' }: JobListProps) {
  if (jobs.length === 0) return null;

  return (
    <Stack gap="md">
      <Text fw={500}>{title}</Text>
      {jobs.map((job) => (
        <Paper key={job.job_id} p="md" withBorder>
          <Group justify="space-between" mb={job.status === 'processing' ? 'xs' : 0}>
            <Group gap="sm">
              {job.status === 'processing' && <Loader size="xs" />}
              {job.status === 'completed' && <IconCheck size={16} color="green" />}
              {job.status === 'failed' && <IconX size={16} color="red" />}
              <Text size="sm" truncate style={{ maxWidth: 200 }}>
                {job.job_id.slice(0, 8)}...
              </Text>
              <Badge color={getStatusColor(job.status)} size="sm">
                {getStatusLabel(job.status)}
              </Badge>
            </Group>
            <Group gap="xs">
              {job.status === 'completed' && (
                <Button
                  size="xs"
                  variant="light"
                  leftSection={<IconDownload size={14} />}
                  onClick={() => onDownload(job.job_id)}
                >
                  Download
                </Button>
              )}
              {(job.status === 'completed' || job.status === 'failed') && (
                <Button
                  size="xs"
                  variant="subtle"
                  color="gray"
                  onClick={() => onRemove(job.job_id)}
                >
                  Dismiss
                </Button>
              )}
            </Group>
          </Group>
          {job.status === 'processing' && job.progress !== undefined && (
            <Progress value={job.progress} size="sm" animated />
          )}
          {job.status === 'failed' && job.error && (
            <Text size="xs" c="red" mt="xs">
              {job.error}
            </Text>
          )}
        </Paper>
      ))}
    </Stack>
  );
}
