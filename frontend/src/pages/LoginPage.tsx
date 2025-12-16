import { Container, Paper, Title, Text, Button, Stack } from '@mantine/core';
import { IconBrandWindows } from '@tabler/icons-react';
import { useAuth } from '../context/AuthContext';

export function LoginPage() {
  const { login, isLoading } = useAuth();

  return (
    <Container size="xs" py={100}>
      <Paper p="xl" radius="md" withBorder>
        <Stack align="center" gap="lg">
          <Title order={1} ta="center">
            Media Toolkit
          </Title>
          <Text c="dimmed" ta="center">
            Convert images, merge PDFs, process videos, and generate AI images.
          </Text>

          <Button
            size="lg"
            leftSection={<IconBrandWindows size={20} />}
            onClick={login}
            loading={isLoading}
            fullWidth
          >
            Sign in with Microsoft
          </Button>

          <Text size="xs" c="dimmed" ta="center">
            Authorized domains: aspendora.com, 3endt.com, ir100.com
          </Text>
        </Stack>
      </Paper>
    </Container>
  );
}
