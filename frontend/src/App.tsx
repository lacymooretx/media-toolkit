import { useState } from 'react';
import { Center, Loader, Container, Title, Text, Button, Stack, Paper } from '@mantine/core';
import { useAuth } from './context/AuthContext';
import { Layout } from './components/Layout';
import { DashboardPage } from './pages/DashboardPage';
import { ImagesPage } from './pages/ImagesPage';
import { PDFsPage } from './pages/PDFsPage';
import { VideosPage } from './pages/VideosPage';
import { AIPage } from './pages/AIPage';
import { UsagePage } from './pages/UsagePage';

// Inline LoginPage to avoid icon import issues
function LoginPage() {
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

function App() {
  const { isAuthenticated, isLoading } = useAuth();
  const [currentPage, setCurrentPage] = useState('dashboard');

  if (isLoading) {
    return (
      <Center h="100vh">
        <Loader size="lg" />
      </Center>
    );
  }

  if (!isAuthenticated) {
    return <LoginPage />;
  }

  const renderPage = () => {
    switch (currentPage) {
      case 'dashboard':
        return <DashboardPage />;
      case 'images':
        return <ImagesPage />;
      case 'pdfs':
        return <PDFsPage />;
      case 'videos':
        return <VideosPage />;
      case 'ai':
        return <AIPage />;
      case 'usage':
        return <UsagePage />;
      default:
        return <DashboardPage />;
    }
  };

  return (
    <Layout currentPage={currentPage} onNavigate={setCurrentPage}>
      {renderPage()}
    </Layout>
  );
}

export default App;
