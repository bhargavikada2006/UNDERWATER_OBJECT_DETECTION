import React from 'react';
import { MotionConfig, motion, useReducedMotion } from 'framer-motion';
import { AppProvider, useApp } from './context/AppContext';
import { AppShell } from './components/layout/AppShell';
import { HomePage } from './pages/HomePage';
import { AquaAwarenessPage } from './pages/AquaAwarenessPage';
import { AquaSafeMapPage } from './pages/AquaSafeMapPage';
import { ImageDetectionPage } from './pages/ImageDetectionPage';
import { VideoDetectionPage } from './pages/VideoDetectionPage';
import { ImageEnhancementPage } from './pages/ImageEnhancementPage';
import { LostObjectFinderPage } from './pages/LostObjectFinderPage';
import { SpatialAnalysisPage } from './pages/SpatialAnalysisPage';
import { PollutionMonitoringPage } from './pages/PollutionMonitoringPage';
import { ImageComparisonPage } from './pages/ImageComparisonPage';
import { BatchProcessingPage } from './pages/BatchProcessingPage';
import { HistoryPage } from './pages/HistoryPage';
import { SettingsPage } from './pages/SettingsPage';
import { AboutPage } from './pages/AboutPage';

const PageRouter: React.FC = () => {
  const { activePage } = useApp();
  const prefersReduced = useReducedMotion();

  const renderPage = () => {
    switch (activePage) {
      case 'home':
        return <HomePage />;
      case 'aqua-awareness':
        return <AquaAwarenessPage />;
      case 'aquasafe-map':
        return <AquaSafeMapPage />;
      case 'image-detection':
        return <ImageDetectionPage />;
      case 'video-detection':
        return <VideoDetectionPage />;
      case 'image-enhancement':
        return <ImageEnhancementPage />;
      case 'lost-object-finder':
        return <LostObjectFinderPage />;
      case 'spatial-analysis':
        return <SpatialAnalysisPage />;
      case 'pollution-monitoring':
        return <PollutionMonitoringPage />;
      case 'image-comparison':
        return <ImageComparisonPage />;
      case 'batch-processing':
        return <BatchProcessingPage />;
      case 'history':
        return <HistoryPage />;
      case 'settings':
        return <SettingsPage />;
      case 'about':
        return <AboutPage />;
      default:
        return <HomePage />;
    }
  };

  return (
    <motion.div
      key={activePage}
      initial={prefersReduced ? false : { opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.16 }}
    >
      {renderPage()}
    </motion.div>
  );
};

const ThemedShell: React.FC = () => {
  const { settings } = useApp();
  const forceReduced = Boolean(settings?.reduced_motion || settings?.animations_enabled === false);
  return (
    <MotionConfig reducedMotion={forceReduced ? 'always' : 'user'}>
      <AppShell>
        <PageRouter />
      </AppShell>
    </MotionConfig>
  );
};

export function App() {
  return (
    <AppProvider>
      <ThemedShell />
    </AppProvider>
  );
}

export default App;
