import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import App from './App';
import './index.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
      <Toaster
        position="top-right"
        toastOptions={{
          duration: 4500,
          style: {
            borderRadius: '12px',
            border: '1px solid #e2e8f0',
            background: '#ffffff',
            color: '#1e293b',
            fontSize: '14px',
            boxShadow: '0 12px 32px rgba(15, 23, 42, 0.12)',
          },
        }}
      />
    </BrowserRouter>
  </React.StrictMode>,
);
