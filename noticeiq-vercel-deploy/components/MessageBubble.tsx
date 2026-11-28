import type { FC } from 'react';

type Props = {
  role: 'user' | 'ai';
  text: string;
};

const MessageBubble: FC<Props> = ({ role, text }) => {
  const isUser = role === 'user';
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'} animate-fade-in`}>
      <div
        className={`max-w-[70%] rounded-lg p-3 ${isUser ? 'bg-primary text-white' : 'bg-surface text-text'}`}
      >
        {text}
      </div>
    </div>
  );
};

export default MessageBubble;
