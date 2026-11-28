import type { FC } from 'react';
import Sidebar from '../components/Sidebar';
import ChatWindow from '../components/ChatWindow';
import BottomInput from '../components/BottomInput';
import PDFUploader from '../components/PDFUploader';
import axios from '../utils/api';
import { useEffect, useState } from 'react';

type Message = { role: 'user' | 'ai'; text: string };

const Home: FC = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isUploading, setIsUploading] = useState(false);

  // Load saved history on mount
  useEffect(() => {
    (async () => {
      try {
        const res = await axios.get('/api/history');
        if (res.data?.history) {
          const hist = res.data.history.map((h: any) => ({
            role: h.role === 'assistant' ? 'ai' : 'user',
            text: h.content,
          }));
          setMessages(hist);
        }
      } catch (e) {
        console.error('Failed to load history', e);
      }
    })();
  }, []);

  const sendMessage = async (msg: string) => {
    const userMsg: Message = { role: 'user', text: msg };
    setMessages((m) => [...m, userMsg]);
    try {
      const res = await axios.post('/api/chat', { query: msg });
      const aiMsg: Message = { role: 'ai', text: res.data?.answer ?? '' };
      setMessages((m) => [...m, aiMsg]);
    } catch (e) {
      console.error('Chat error', e);
      const errMsg: Message = { role: 'ai', text: 'Error contacting AI service.' };
      setMessages((m) => [...m, errMsg]);
    }
  };

  const handlePDF = async (file: File) => {
    setIsUploading(true);
    const form = new FormData();
    form.append('file', file);
    try {
      await axios.post('/api/upload', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      // PDF uploaded – you could trigger re‑index here.
    } catch (e) {
      console.error('Upload error', e);
    }
    setIsUploading(false);
  };

  return (
    <div className="flex h-screen bg-background text-text dark">
      <Sidebar messages={messages} />
      <div className="flex flex-col flex-1 overflow-hidden">
        <PDFUploader onUpload={handlePDF} uploading={isUploading} />
        <ChatWindow messages={messages} />
        <BottomInput onSend={sendMessage} />
      </div>
    </div>
  );
};

export default Home;
