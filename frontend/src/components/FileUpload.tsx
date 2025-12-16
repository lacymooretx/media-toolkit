import { Group, Text, rem, Progress, Stack, Paper, CloseButton } from '@mantine/core';
import { Dropzone } from '@mantine/dropzone';
import type { DropzoneProps, FileWithPath } from '@mantine/dropzone';
import { IconUpload, IconX, IconFile } from '@tabler/icons-react';

interface UploadProgress {
  filename: string;
  progress: number;
  status: 'pending' | 'uploading' | 'completed' | 'error';
  error?: string;
}

interface FileUploadProps extends Partial<DropzoneProps> {
  onDrop: (files: FileWithPath[]) => void;
  uploads?: UploadProgress[];
  maxSize?: number;
  multiple?: boolean;
  title?: string;
  description?: string;
}

export function FileUpload({
  onDrop,
  uploads = [],
  accept,
  maxSize = 10 * 1024 * 1024 * 1024, // 10GB default
  multiple = true,
  title = 'Drag files here or click to select',
  description = 'Upload files for processing',
  ...props
}: FileUploadProps) {
  return (
    <Stack gap="md">
      <Dropzone
        onDrop={onDrop}
        maxSize={maxSize}
        accept={accept}
        multiple={multiple}
        {...props}
      >
        <Group justify="center" gap="xl" mih={150} style={{ pointerEvents: 'none' }}>
          <Dropzone.Accept>
            <IconUpload
              style={{
                width: rem(52),
                height: rem(52),
                color: 'var(--mantine-color-blue-6)',
              }}
              stroke={1.5}
            />
          </Dropzone.Accept>
          <Dropzone.Reject>
            <IconX
              style={{
                width: rem(52),
                height: rem(52),
                color: 'var(--mantine-color-red-6)',
              }}
              stroke={1.5}
            />
          </Dropzone.Reject>
          <Dropzone.Idle>
            <IconFile
              style={{
                width: rem(52),
                height: rem(52),
                color: 'var(--mantine-color-dimmed)',
              }}
              stroke={1.5}
            />
          </Dropzone.Idle>

          <div>
            <Text size="lg" inline>
              {title}
            </Text>
            <Text size="sm" c="dimmed" inline mt={7}>
              {description}
            </Text>
          </div>
        </Group>
      </Dropzone>

      {uploads.length > 0 && (
        <Stack gap="xs">
          {uploads.map((upload, index) => (
            <Paper key={index} p="sm" withBorder>
              <Group justify="space-between" mb={upload.status === 'uploading' ? 'xs' : 0}>
                <Group gap="xs">
                  <IconFile size={16} />
                  <Text size="sm" truncate style={{ maxWidth: 200 }}>
                    {upload.filename}
                  </Text>
                </Group>
                <Group gap="xs">
                  <Text size="xs" c="dimmed">
                    {upload.status === 'completed'
                      ? 'Done'
                      : upload.status === 'error'
                      ? upload.error || 'Error'
                      : `${upload.progress}%`}
                  </Text>
                  {upload.status === 'error' && <CloseButton size="xs" />}
                </Group>
              </Group>
              {upload.status === 'uploading' && (
                <Progress value={upload.progress} size="sm" animated />
              )}
              {upload.status === 'completed' && (
                <Progress value={100} size="sm" color="green" />
              )}
              {upload.status === 'error' && (
                <Progress value={100} size="sm" color="red" />
              )}
            </Paper>
          ))}
        </Stack>
      )}
    </Stack>
  );
}
