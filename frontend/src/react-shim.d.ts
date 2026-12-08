declare namespace React {
  class Component<P = {}, S = {}> {
    constructor(props: P);
    readonly props: Readonly<P>;
    state: Readonly<S>;
    setState(state: Partial<S> | ((prev: Readonly<S>) => Partial<S>), callback?: () => void): void;
    render(): any;
  }
  function createElement(type: any, props?: any, ...children: any[]): any;
}
declare const ReactDOM: { render(component: any, container: Element | null): void };
declare namespace JSX { interface IntrinsicElements { [elem: string]: any } }
