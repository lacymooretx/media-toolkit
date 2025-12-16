import { useState, useCallback, useEffect } from 'react';
import {
  Container,
  Title,
  Stack,
  Paper,
  Button,
  Group,
  Text,
  TextInput,
  Tabs,
  ActionIcon,
  Badge,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconFileTypePdf, IconArrowsMoveVertical, IconGripVertical } from '@tabler/icons-react';
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
} from '@dnd-kit/core';
import type { DragEndEvent } from '@dnd-kit/core';
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { FileUpload } from '../components/FileUpload';
import { JobList } from '../components/JobList';
import { useFileUpload } from '../hooks/useFileUpload';
import { useJobPoller } from '../hooks/useJobPoller';
import { pdfApi, uploadApi } from '../api/client';
import type { UploadedFile } from '../types';

const PDF_ACCEPT = {
  'application/pdf': ['.pdf'],
};

interface SortableItemProps {
  file: UploadedFile;
  onRemove: () => void;
}

function SortableItem({ file, onRemove }: SortableItemProps) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: file.key,
  });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.5 : 1,
  };

  return (
    <Paper ref={setNodeRef} style={style} p="sm" withBorder>
      <Group justify="space-between">
        <Group gap="sm">
          <ActionIcon variant="subtle" {...attributes} {...listeners} style={{ cursor: 'grab' }}>
            <IconGripVertical size={16} />
          </ActionIcon>
          <IconFileTypePdf size={20} color="red" />
          <Text size="sm" truncate style={{ maxWidth: 200 }}>
            {file.filename}
          </Text>
        </Group>
        <ActionIcon variant="subtle" color="red" onClick={onRemove}>
          &times;
        </ActionIcon>
      </Group>
    </Paper>
  );
}

export function PDFsPage() {
  const { uploads, uploadedFiles, uploadFiles, setUploadedFiles } = useFileUpload();
  const [orderedFiles, setOrderedFiles] = useState<UploadedFile[]>([]);
  const [splitFileKey, setSplitFileKey] = useState<string>('');
  const [splitRanges, setSplitRanges] = useState('');
  const [processing, setProcessing] = useState(false);

  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  );

  const { jobs, addJob, removeJob } = useJobPoller(pdfApi.getJobStatus, {
    onComplete: () => {
      notifications.show({
        title: 'PDF Processing Complete',
        message: 'Your PDF has been processed successfully',
        color: 'green',
      });
    },
    onError: (job) => {
      notifications.show({
        title: 'PDF Processing Failed',
        message: job.error || 'An error occurred',
        color: 'red',
      });
    },
  });

  // Load existing PDF files on mount
  useEffect(() => {
    const loadFiles = async () => {
      try {
        const files = await uploadApi.listFiles();
        const pdfFiles = files.filter((f) => f.content_type === 'application/pdf');
        setUploadedFiles(pdfFiles);
      } catch (error) {
        console.error('Error loading files:', error);
      }
    };
    loadFiles();
  }, [setUploadedFiles]);

  // Sync orderedFiles with uploadedFiles
  useEffect(() => {
    setOrderedFiles((prev) => {
      const existingKeys = new Set(prev.map((f) => f.key));
      const newFiles = uploadedFiles.filter((f) => !existingKeys.has(f.key));
      return [...prev, ...newFiles];
    });
  }, [uploadedFiles]);

  const handleDrop = useCallback(
    async (files: File[]) => {
      await uploadFiles(files);
    },
    [uploadFiles]
  );

  const handleDragEnd = useCallback((event: DragEndEvent) => {
    const { active, over } = event;

    if (over && active.id !== over.id) {
      setOrderedFiles((items) => {
        const oldIndex = items.findIndex((item) => item.key === active.id);
        const newIndex = items.findIndex((item) => item.key === over.id);
        return arrayMove(items, oldIndex, newIndex);
      });
    }
  }, []);

  const handleRemoveFromOrder = useCallback((key: string) => {
    setOrderedFiles((prev) => prev.filter((f) => f.key !== key));
  }, []);

  const handleMerge = useCallback(async () => {
    if (orderedFiles.length < 2) {
      notifications.show({
        title: 'Not enough PDFs',
        message: 'Please add at least 2 PDFs to merge',
        color: 'yellow',
      });
      return;
    }

    setProcessing(true);
    try {
      const job = await pdfApi.merge({
        file_keys: orderedFiles.map((f) => f.key),
      });
      addJob(job);
      notifications.show({
        title: 'Merge Started',
        message: `Merging ${orderedFiles.length} PDFs`,
        color: 'blue',
      });
    } catch {
      notifications.show({
        title: 'Error',
        message: 'Failed to start merge',
        color: 'red',
      });
    } finally {
      setProcessing(false);
    }
  }, [orderedFiles, addJob]);

  const handleSplit = useCallback(async () => {
    if (!splitFileKey) {
      notifications.show({
        title: 'No PDF selected',
        message: 'Please select a PDF to split',
        color: 'yellow',
      });
      return;
    }

    if (!splitRanges.trim()) {
      notifications.show({
        title: 'No ranges specified',
        message: 'Please specify page ranges (e.g., 1-5, 8, 10-12)',
        color: 'yellow',
      });
      return;
    }

    setProcessing(true);
    try {
      const job = await pdfApi.split({
        file_key: splitFileKey,
        ranges: splitRanges,
      });
      addJob(job);
      notifications.show({
        title: 'Split Started',
        message: 'Splitting PDF',
        color: 'blue',
      });
    } catch {
      notifications.show({
        title: 'Error',
        message: 'Failed to start split',
        color: 'red',
      });
    } finally {
      setProcessing(false);
    }
  }, [splitFileKey, splitRanges, addJob]);

  const handleDownload = useCallback(async (jobId: string) => {
    try {
      const url = await pdfApi.downloadResult(jobId);
      window.open(url, '_blank');
    } catch {
      notifications.show({
        title: 'Download Failed',
        message: 'Could not download the processed PDF',
        color: 'red',
      });
    }
  }, []);

  return (
    <Container size="lg">
      <Stack gap="xl">
        <div>
          <Title order={2}>PDF Tools</Title>
          <Text c="dimmed">Merge multiple PDFs or split PDFs by page ranges</Text>
        </div>

        <Paper p="md" withBorder>
          <FileUpload
            onDrop={handleDrop}
            uploads={uploads}
            accept={PDF_ACCEPT}
            title="Drop PDFs here"
            description="Upload PDFs for merging or splitting"
          />
        </Paper>

        <Tabs defaultValue="merge">
          <Tabs.List>
            <Tabs.Tab value="merge">Merge PDFs</Tabs.Tab>
            <Tabs.Tab value="split">Split PDF</Tabs.Tab>
          </Tabs.List>

          <Tabs.Panel value="merge" pt="md">
            <Stack gap="md">
              {orderedFiles.length === 0 ? (
                <Text c="dimmed" ta="center" py="xl">
                  Upload PDFs above to merge them
                </Text>
              ) : (
                <>
                  <Group gap="xs">
                    <IconArrowsMoveVertical size={16} />
                    <Text size="sm" c="dimmed">
                      Drag to reorder PDFs
                    </Text>
                    <Badge size="sm">{orderedFiles.length} PDFs</Badge>
                  </Group>

                  <DndContext
                    sensors={sensors}
                    collisionDetection={closestCenter}
                    onDragEnd={handleDragEnd}
                  >
                    <SortableContext
                      items={orderedFiles.map((f) => f.key)}
                      strategy={verticalListSortingStrategy}
                    >
                      <Stack gap="xs">
                        {orderedFiles.map((file) => (
                          <SortableItem
                            key={file.key}
                            file={file}
                            onRemove={() => handleRemoveFromOrder(file.key)}
                          />
                        ))}
                      </Stack>
                    </SortableContext>
                  </DndContext>

                  <Button
                    leftSection={<IconFileTypePdf size={18} />}
                    onClick={handleMerge}
                    loading={processing}
                    disabled={orderedFiles.length < 2}
                  >
                    Merge {orderedFiles.length} PDFs
                  </Button>
                </>
              )}
            </Stack>
          </Tabs.Panel>

          <Tabs.Panel value="split" pt="md">
            <Stack gap="md">
              {uploadedFiles.length === 0 ? (
                <Text c="dimmed" ta="center" py="xl">
                  Upload a PDF above to split it
                </Text>
              ) : (
                <>
                  <Stack gap="xs">
                    <Text size="sm" fw={500}>
                      Select PDF to split
                    </Text>
                    {uploadedFiles.map((file) => (
                      <Paper
                        key={file.key}
                        p="sm"
                        withBorder
                        style={{
                          cursor: 'pointer',
                          borderColor:
                            splitFileKey === file.key ? 'var(--mantine-color-blue-5)' : undefined,
                        }}
                        onClick={() => setSplitFileKey(file.key)}
                      >
                        <Group gap="sm">
                          <IconFileTypePdf size={20} color="red" />
                          <Text size="sm">{file.filename}</Text>
                        </Group>
                      </Paper>
                    ))}
                  </Stack>

                  <TextInput
                    label="Page Ranges"
                    description="Enter page ranges separated by commas (e.g., 1-5, 8, 10-12)"
                    placeholder="1-5, 8, 10-12"
                    value={splitRanges}
                    onChange={(e) => setSplitRanges(e.target.value)}
                  />

                  <Button
                    leftSection={<IconFileTypePdf size={18} />}
                    onClick={handleSplit}
                    loading={processing}
                    disabled={!splitFileKey || !splitRanges.trim()}
                  >
                    Split PDF
                  </Button>
                </>
              )}
            </Stack>
          </Tabs.Panel>
        </Tabs>

        <JobList jobs={jobs} onDownload={handleDownload} onRemove={removeJob} title="PDF Jobs" />
      </Stack>
    </Container>
  );
}
