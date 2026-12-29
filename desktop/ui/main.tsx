import React from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';
import { App } from './App';
import { rendersInSoftware } from './lib/software-rendering';

if (rendersInSoftware()) document.documentElement.classList.add('sg-still');

createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
