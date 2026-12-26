import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { MarketProvider } from './context/MarketContext';
import { AIProvider } from './context/AIContext';
import Navbar from './components/common/Navbar';
import DisclaimerFooter from './components/common/DisclaimerFooter';
import AISettingsModal from './components/common/AISettingsModal';
import HomeOverview from './pages/HomeOverview';
import HomeDashboard from './pages/HomeDashboard';
import CryptoDashboard from './pages/CryptoDashboard';
import AssetDetail from './pages/AssetDetail';
import SpotDrawdownScanner from './pages/SpotDrawdownScanner';
import ChartImageSearch from './pages/ChartImageSearch';

export default function App() {
  return (
    <MarketProvider>
      <AIProvider>
        <BrowserRouter>
          <div className="min-h-screen flex flex-col bg-transparent font-body text-on-surface antialiased selection:bg-primary selection:text-on-primary">
            <Navbar />
            <AISettingsModal />
            <main className="w-full pt-40 pb-16 bg-transparent flex-1 px-4 sm:px-6 xl:px-10">
              <Routes>
                <Route path="/" element={<HomeOverview />} />
                <Route path="/screener" element={<HomeDashboard />} />
                <Route path="/crypto" element={<CryptoDashboard />} />
                <Route path="/spot-scanner" element={<SpotDrawdownScanner />} />
                <Route path="/chart-image-search" element={<ChartImageSearch />} />
                <Route path="/analysis/:symbol" element={<AssetDetail />} />
                <Route path="/analysis" element={<Navigate to="/analysis/BTC_USDT" replace />} />
                <Route path="/forex" element={<Navigate to="/screener" replace />} />
                <Route path="/stocks" element={<Navigate to="/screener" replace />} />
              </Routes>
            </main>
            <DisclaimerFooter />
          </div>
        </BrowserRouter>
      </AIProvider>
    </MarketProvider>
  );
}
