public class fntest_simp_05 {
    public static int f1(){return 1;}
    public static int f2(){return 2;}
    public static int f3(){return 3;}
    
    public static int f4(){
        int a = f1();
        int b = f2();
        int c = f3();
        int d = a + b;
        int e = c + 4;
        System.out.println(e);
        System.out.println("here is a seperating line");
        return d;
    }

    public static void main(String[] args) {
        int a = f4();
    }
}
