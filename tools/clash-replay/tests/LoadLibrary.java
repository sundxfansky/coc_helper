/** Plain ART load check, no game Java classes, application or activity. */
public final class LoadLibrary {
    public static void main(String[] args) {
        System.out.println("probe:load");
        try {
            System.load(args[0]);
            System.out.println("probe:loaded");
        } catch (LinkageError e) {
            System.err.println(e);
            System.exit(1);
        }
    }
}
