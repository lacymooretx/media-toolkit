import { useState, useCallback, useEffect } from 'react';
import {
  Container,
  Title,
  Stack,
  Paper,
  Button,
  Group,
  Text,
  Select,
  Textarea,
  Tabs,
  SimpleGrid,
  Badge,
  Alert,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import {
  IconSparkles,
  IconWand,
  IconEraser,
  IconInfoCircle,
} from '@tabler/icons-react';
import { FileUpload } from '../components/FileUpload';
import { FileList } from '../components/FileList';
import { JobList } from '../components/JobList';
import { useFileUpload } from '../hooks/useFileUpload';
import { useJobPoller } from '../hooks/useJobPoller';
import { aiApi, uploadApi } from '../api/client';
import type { UploadedFile } from '../types';

const IMAGE_ACCEPT = {
  'image/*': ['.png', '.jpg', '.jpeg', '.webp'],
};

const STYLES = [
  { value: 'photorealistic', label: 'Photorealistic' },
  { value: 'digital_art', label: 'Digital Art' },
  { value: 'oil_painting', label: 'Oil Painting' },
  { value: 'watercolor', label: 'Watercolor' },
  { value: 'sketch', label: 'Sketch' },
  { value: 'anime', label: 'Anime' },
  { value: '3d_render', label: '3D Render' },
  { value: 'pixel_art', label: 'Pixel Art' },
  { value: 'minimalist', label: 'Minimalist' },
  { value: 'vintage', label: 'Vintage' },
];

const ASPECT_RATIOS = [
  { value: 'square', label: 'Square (1:1)' },
  { value: 'landscape', label: 'Landscape (16:9)' },
  { value: 'portrait', label: 'Portrait (9:16)' },
  { value: 'wide', label: 'Wide (21:9)' },
  { value: 'tall', label: 'Tall (9:21)' },
];

export function AIPage() {
  const { uploads, uploadedFiles, uploadFiles, setUploadedFiles } = useFileUpload();
  const [selectedFile, setSelectedFile] = useState<string>('');
  const [processing, setProcessing] = useState(false);
  const [apiAvailable, setApiAvailable] = useState(true);

  // Generate options
  const [generatePrompt, setGeneratePrompt] = useState('');
  const [generateStyle, setGenerateStyle] = useState<string>('photorealistic');
  const [generateAspectRatio, setGenerateAspectRatio] = useState<string>('square');

  // Edit options
  const [editPrompt, setEditPrompt] = useState('');

  // Description result
  const [description, setDescription] = useState<Record<string, unknown> | null>(null);

  const { jobs, addJob, removeJob } = useJobPoller(aiApi.getJobStatus, {
    onComplete: () => {
      notifications.show({
        title: 'AI Processing Complete',
        message: 'Your image has been processed successfully',
        color: 'green',
      });
    },
    onError: (job) => {
      notifications.show({
        title: 'AI Processing Failed',
        message: job.error || 'An error occurred',
        color: 'red',
      });
    },
  });

  // Check API availability and load existing images
  useEffect(() => {
    const init = async () => {
      try {
        const [options, files] = await Promise.all([
          aiApi.getOptions(),
          uploadApi.listFiles(),
        ]);
        setApiAvailable(options.api_available);
        const imageFiles = files.filter((f) => f.content_type.startsWith('image/'));
        setUploadedFiles(imageFiles);
      } catch (error) {
        console.error('Error initializing:', error);
      }
    };
    init();
  }, [setUploadedFiles]);

  const handleDrop = useCallback(
    async (files: File[]) => {
      await uploadFiles(files);
    },
    [uploadFiles]
  );

  const handleSelect = useCallback((key: string) => {
    setSelectedFile((prev) => (prev === key ? '' : key));
    setDescription(null);
  }, []);

  const handleGenerate = useCallback(async () => {
    if (!generatePrompt.trim()) {
      notifications.show({
        title: 'No prompt',
        message: 'Please enter a description for the image',
        color: 'yellow',
      });
      return;
    }

    setProcessing(true);
    try {
      const job = await aiApi.generate({
        prompt: generatePrompt,
        style: generateStyle,
        aspect_ratio: generateAspectRatio,
      });
      addJob(job);
      notifications.show({
        title: 'Generation Started',
        message: 'Creating your image with AI',
        color: 'blue',
      });
    } catch {
      notifications.show({
        title: 'Error',
        message: 'Failed to start generation',
        color: 'red',
      });
    } finally {
      setProcessing(false);
    }
  }, [generatePrompt, generateStyle, generateAspectRatio, addJob]);

  const handleEdit = useCallback(async () => {
    if (!selectedFile) {
      notifications.show({
        title: 'No image selected',
        message: 'Please select an image to edit',
        color: 'yellow',
      });
      return;
    }

    if (!editPrompt.trim()) {
      notifications.show({
        title: 'No prompt',
        message: 'Please describe the edit you want',
        color: 'yellow',
      });
      return;
    }

    setProcessing(true);
    try {
      const job = await aiApi.edit({
        file_key: selectedFile,
        prompt: editPrompt,
      });
      addJob(job);
      notifications.show({
        title: 'Edit Started',
        message: 'Editing your image with AI',
        color: 'blue',
      });
    } catch {
      notifications.show({
        title: 'Error',
        message: 'Failed to start edit',
        color: 'red',
      });
    } finally {
      setProcessing(false);
    }
  }, [selectedFile, editPrompt, addJob]);

  const handleRemoveBackground = useCallback(async () => {
    if (!selectedFile) {
      notifications.show({
        title: 'No image selected',
        message: 'Please select an image',
        color: 'yellow',
      });
      return;
    }

    setProcessing(true);
    try {
      const job = await aiApi.removeBackground(selectedFile);
      addJob(job);
      notifications.show({
        title: 'Processing Started',
        message: 'Removing background from your image',
        color: 'blue',
      });
    } catch {
      notifications.show({
        title: 'Error',
        message: 'Failed to start background removal',
        color: 'red',
      });
    } finally {
      setProcessing(false);
    }
  }, [selectedFile, addJob]);

  const handleDescribe = useCallback(async () => {
    if (!selectedFile) {
      notifications.show({
        title: 'No image selected',
        message: 'Please select an image',
        color: 'yellow',
      });
      return;
    }

    setProcessing(true);
    try {
      const job = await aiApi.describe({ file_key: selectedFile });
      addJob(job);
      notifications.show({
        title: 'Analysis Started',
        message: 'Analyzing your image with AI',
        color: 'blue',
      });
    } catch {
      notifications.show({
        title: 'Error',
        message: 'Failed to start analysis',
        color: 'red',
      });
    } finally {
      setProcessing(false);
    }
  }, [selectedFile, addJob]);

  const handleDownload = useCallback(async (jobId: string) => {
    try {
      const url = await aiApi.downloadResult(jobId);
      window.open(url, '_blank');
    } catch {
      notifications.show({
        title: 'Download Failed',
        message: 'Could not download the result',
        color: 'red',
      });
    }
  }, []);

  const handleDeleteFile = useCallback(
    async (key: string) => {
      try {
        await uploadApi.deleteFile(key);
        setUploadedFiles((prev: UploadedFile[]) => prev.filter((f) => f.key !== key));
        if (selectedFile === key) setSelectedFile('');
      } catch {
        notifications.show({
          title: 'Delete Failed',
          message: 'Could not delete the file',
          color: 'red',
        });
      }
    },
    [selectedFile, setUploadedFiles]
  );

  return (
    <Container size="lg">
      <Stack gap="xl">
        <div>
          <Title order={2}>AI Image Editor</Title>
          <Text c="dimmed">Generate images, edit with AI, or remove backgrounds</Text>
        </div>

        {!apiAvailable && (
          <Alert icon={<IconInfoCircle size={16} />} title="API Not Configured" color="yellow">
            The Gemini API key is not configured. AI features are unavailable.
          </Alert>
        )}

        <Tabs defaultValue="generate">
          <Tabs.List>
            <Tabs.Tab value="generate" leftSection={<IconSparkles size={16} />}>
              Generate
            </Tabs.Tab>
            <Tabs.Tab value="edit" leftSection={<IconWand size={16} />}>
              Edit Image
            </Tabs.Tab>
            <Tabs.Tab value="background" leftSection={<IconEraser size={16} />}>
              Remove Background
            </Tabs.Tab>
            <Tabs.Tab value="describe" leftSection={<IconInfoCircle size={16} />}>
              Describe
            </Tabs.Tab>
          </Tabs.List>

          <Tabs.Panel value="generate" pt="md">
            <Paper p="md" withBorder>
              <Stack gap="md">
                <Textarea
                  label="Describe the image you want to create"
                  placeholder="A majestic mountain landscape at sunset with snow-capped peaks..."
                  value={generatePrompt}
                  onChange={(e) => setGeneratePrompt(e.target.value)}
                  minRows={3}
                  maxRows={6}
                  autosize
                />

                <SimpleGrid cols={2}>
                  <Select
                    label="Style"
                    value={generateStyle}
                    onChange={(v) => v && setGenerateStyle(v)}
                    data={STYLES}
                  />

                  <Select
                    label="Aspect Ratio"
                    value={generateAspectRatio}
                    onChange={(v) => v && setGenerateAspectRatio(v)}
                    data={ASPECT_RATIOS}
                  />
                </SimpleGrid>

                <Button
                  leftSection={<IconSparkles size={18} />}
                  onClick={handleGenerate}
                  loading={processing}
                  disabled={!apiAvailable}
                >
                  Generate Image
                </Button>
              </Stack>
            </Paper>
          </Tabs.Panel>

          <Tabs.Panel value="edit" pt="md">
            <Stack gap="md">
              <Paper p="md" withBorder>
                <FileUpload
                  onDrop={handleDrop}
                  uploads={uploads}
                  accept={IMAGE_ACCEPT}
                  title="Drop an image to edit"
                  description="Upload an image to edit with AI"
                />
              </Paper>

              {uploadedFiles.length > 0 && (
                <Paper p="md" withBorder>
                  <FileList
                    files={uploadedFiles}
                    selectedFiles={selectedFile ? [selectedFile] : []}
                    onSelect={handleSelect}
                    onDelete={handleDeleteFile}
                    selectable
                    title="Select an image to edit"
                  />
                </Paper>
              )}

              {selectedFile && (
                <Paper p="md" withBorder>
                  <Stack gap="md">
                    <Textarea
                      label="Describe the edit you want"
                      placeholder="Add a rainbow in the sky, change the background to a beach..."
                      value={editPrompt}
                      onChange={(e) => setEditPrompt(e.target.value)}
                      minRows={2}
                    />

                    <Button
                      leftSection={<IconWand size={18} />}
                      onClick={handleEdit}
                      loading={processing}
                      disabled={!apiAvailable}
                    >
                      Edit Image
                    </Button>
                  </Stack>
                </Paper>
              )}
            </Stack>
          </Tabs.Panel>

          <Tabs.Panel value="background" pt="md">
            <Stack gap="md">
              <Paper p="md" withBorder>
                <FileUpload
                  onDrop={handleDrop}
                  uploads={uploads}
                  accept={IMAGE_ACCEPT}
                  title="Drop an image"
                  description="Upload an image to remove its background"
                />
              </Paper>

              {uploadedFiles.length > 0 && (
                <Paper p="md" withBorder>
                  <FileList
                    files={uploadedFiles}
                    selectedFiles={selectedFile ? [selectedFile] : []}
                    onSelect={handleSelect}
                    onDelete={handleDeleteFile}
                    selectable
                    title="Select an image"
                  />
                </Paper>
              )}

              {selectedFile && (
                <Button
                  leftSection={<IconEraser size={18} />}
                  onClick={handleRemoveBackground}
                  loading={processing}
                  disabled={!apiAvailable}
                >
                  Remove Background
                </Button>
              )}
            </Stack>
          </Tabs.Panel>

          <Tabs.Panel value="describe" pt="md">
            <Stack gap="md">
              <Paper p="md" withBorder>
                <FileUpload
                  onDrop={handleDrop}
                  uploads={uploads}
                  accept={IMAGE_ACCEPT}
                  title="Drop an image"
                  description="Upload an image to analyze with AI"
                />
              </Paper>

              {uploadedFiles.length > 0 && (
                <Paper p="md" withBorder>
                  <FileList
                    files={uploadedFiles}
                    selectedFiles={selectedFile ? [selectedFile] : []}
                    onSelect={handleSelect}
                    onDelete={handleDeleteFile}
                    selectable
                    title="Select an image to analyze"
                  />
                </Paper>
              )}

              {selectedFile && (
                <Button
                  leftSection={<IconInfoCircle size={18} />}
                  onClick={handleDescribe}
                  loading={processing}
                  disabled={!apiAvailable}
                >
                  Analyze Image
                </Button>
              )}

              {description && (
                <Paper p="md" withBorder>
                  <Stack gap="sm">
                    <Text fw={500}>AI Analysis</Text>
                    {typeof description.description === 'string' && (
                      <Text size="sm">{description.description}</Text>
                    )}
                    {Array.isArray(description.tags) && description.tags.length > 0 && (
                      <Group gap="xs">
                        {description.tags.map((tag, index) => (
                          <Badge key={index} size="sm" variant="light">
                            {String(tag)}
                          </Badge>
                        ))}
                      </Group>
                    )}
                  </Stack>
                </Paper>
              )}
            </Stack>
          </Tabs.Panel>
        </Tabs>

        <JobList jobs={jobs} onDownload={handleDownload} onRemove={removeJob} title="AI Jobs" />
      </Stack>
    </Container>
  );
}
