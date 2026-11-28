import MessageBubble from '@/components/MessageBubble';
import type { FC } from 'react';

type Props = {
  messages: Array<{ role: 'user' | 'ai'; text: string }>;
};

const ChatWindow: FC<Props> = ({ messages }) => {
  return (
    <section className="flex-1 overflow-y-auto p-4 space-y-4">
      {messages.map((msg, idx) => (
        <MessageBubble key={idx} role={msg.role} text={msg.text} />
      ))}
    </section>
  );
};

export default ChatWindow;
