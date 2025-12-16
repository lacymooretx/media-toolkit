import { Paper, Text, Group, ActionIcon, Badge, Stack, Checkbox } from '@mantine/core';
import { IconTrash, IconDownload, IconFile, IconPhoto, IconFileTypePdf, IconVideo } from '@tabler/icons-react';
import type { UploadedFile } from '../types';

interface FileListProps {
  files: UploadedFile[];
  selectedFiles?: string[];
  onSelect?: (key: string) => void;
  onDelete?: (key: string) => void;
  onDownload?: (key: string) => void;
  selectable?: boolean;
  title?: string;
}

function getFileIcon(contentType: string) {
  if (contentType.startsWith('image/')) return IconPhoto;
  if (contentType === 'application/pdf') return IconFileTypePdf;
  if (contentType.startsWith('video/')) return IconVideo;
  return IconFile;
}

function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

export function FileList({
  files,
  selectedFiles = [],
  onSelect,
  onDelete,
  onDownload,
  selectable = false,
  title = 'Files',
}: FileListProps) {
  if (files.length === 0) {
    return (
      <Text c="dimmed" ta="center" py="xl">
        No files uploaded yet
      </Text>
    );
  }

  return (
    <Stack gap="md">
      {title && <Text fw={500}>{title}</Text>}
      {files.map((file) => {
        const Icon = getFileIcon(file.content_type);
        const isSelected = selectedFiles.includes(file.key);

        return (
          <Paper
            key={file.key}
            p="sm"
            withBorder
            style={{
              cursor: selectable ? 'pointer' : 'default',
              borderColor: isSelected ? 'var(--mantine-color-blue-5)' : undefined,
            }}
            onClick={() => selectable && onSelect?.(file.key)}
          >
            <Group justify="space-between">
              <Group gap="sm">
                {selectable && (
                  <Checkbox
                    checked={isSelected}
                    onChange={() => onSelect?.(file.key)}
                    onClick={(e) => e.stopPropagation()}
                  />
                )}
                <Icon size={20} />
                <div>
                  <Text size="sm" truncate style={{ maxWidth: 250 }}>
                    {file.filename}
                  </Text>
                  <Group gap="xs">
                    <Badge size="xs" variant="light">
                      {file.content_type.split('/')[1]?.toUpperCase() || 'FILE'}
                    </Badge>
                    <Text size="xs" c="dimmed">
                      {formatBytes(file.size)}
                    </Text>
                  </Group>
                </div>
              </Group>
              <Group gap="xs">
                {onDownload && (
                  <ActionIcon
                    variant="subtle"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDownload(file.key);
                    }}
                  >
                    <IconDownload size={16} />
                  </ActionIcon>
                )}
                {onDelete && (
                  <ActionIcon
                    variant="subtle"
                    color="red"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDelete(file.key);
                    }}
                  >
                    <IconTrash size={16} />
                  </ActionIcon>
                )}
              </Group>
            </Group>
          </Paper>
        );
      })}
    </Stack>
  );
}
